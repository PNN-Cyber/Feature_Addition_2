from __future__ import annotations

import logging
import os
import re
import time
from collections import Counter
from concurrent.futures import ThreadPoolExecutor, as_completed
from datetime import date, datetime, timedelta, timezone
from threading import Lock
from typing import Any, Sequence
from zoneinfo import ZoneInfo

import requests
from sqlalchemy import or_, select
from sqlalchemy.orm import Session, selectinload

from internship_activity_tracker.application.exceptions import AppError, ForbiddenError, NotFoundError
from internship_activity_tracker.application.serializers import batch_to_dict, user_to_dict
from internship_activity_tracker.infrastructure.corpus.client import CorpusClient
from internship_activity_tracker.infrastructure.models import Batch, Team, User

logger = logging.getLogger(__name__)

IST = ZoneInfo("Asia/Kolkata")
AUDIO_EXTENSIONS = {".mp3", ".wav", ".ogg", ".aac", ".flac", ".m4a", ".opus", ".weba", ".webm", ".mp4"}
DATE_KEY_PATTERN = re.compile(r"^\d{4}-\d{2}-\d{2}$")
STANDUP_ALIAS_ENV_KEY = "STANDUP_LABEL_ALIASES"
INTERNSHIP_ALIAS_ENV_KEY = "INTERNSHIP_LABEL_ALIASES"
REQUIRED_STANDUP_COUNT = 4
STANDUP_DEFAULT_ALIASES = ["standup", "stand-up"]
INTERNSHIP_DEFAULT_ALIASES = ["internship"]
CORPUS_TRANSIENT_STATUS_CODES = {502, 503, 504}
CORPUS_FETCH_MAX_RETRIES = 2
CORPUS_FETCH_WORKERS = max(1, int(os.getenv("CORPUS_FETCH_WORKERS", "8")))
STANDUP_MISS_STREAK_THRESHOLD = max(1, int(os.getenv("STANDUP_MISS_STREAK_THRESHOLD", "3")))

STANDUP_SLOT_DEFINITIONS = [
    {
        "slot_id": "S1",
        "label": "Standup 1",
        "window_label": "08:00-08:30",
        "start_minutes": 8 * 60,
        "end_minutes": 8 * 60 + 30,
    },
    {
        "slot_id": "S2",
        "label": "Standup 2",
        "window_label": "12:00-12:30",
        "start_minutes": 12 * 60,
        "end_minutes": 12 * 60 + 30,
    },
    {
        "slot_id": "S3",
        "label": "Standup 3",
        "window_label": "14:00-14:30",
        "start_minutes": 14 * 60,
        "end_minutes": 14 * 60 + 30,
    },
    {
        "slot_id": "S4",
        "label": "Standup 4",
        "window_label": "16:30-17:00",
        "start_minutes": 16 * 60 + 30,
        "end_minutes": 17 * 60,
    },
]
STANDUP_ACCEPTANCE_START_SECONDS = 8 * 60 * 60
STANDUP_ACCEPTANCE_END_SECONDS = 17 * 60 * 60 + 30 * 60


def _parse_date_key(value: str) -> date:
    if not DATE_KEY_PATTERN.match(value):
        raise AppError("date must be in YYYY-MM-DD format.", status_code=400)
    try:
        return date.fromisoformat(value)
    except ValueError as exc:
        raise AppError("date must be a valid date.", status_code=400) from exc


def _date_key(value: date | datetime) -> str:
    if isinstance(value, datetime):
        value = value.astimezone(IST).date()
    return value.isoformat()


def _today_key() -> str:
    return _date_key(datetime.now(IST))


def _trailing_date_keys(end_key: str, days_back: int) -> list[str]:
    end_day = _parse_date_key(end_key)
    return [_date_key(end_day - timedelta(days=offset)) for offset in range(days_back, -1, -1)]


def _week_date_keys(anchor_key: str) -> list[str]:
    anchor = _parse_date_key(anchor_key)
    start = anchor - timedelta(days=anchor.weekday())
    return [_date_key(start + timedelta(days=offset)) for offset in range(7)]


def _split_label_text(value: str) -> list[str]:
    cleaned = value.strip()
    if not cleaned:
        return []
    return [
        part.strip().strip("[](){}'\"`").strip()
        for part in re.split(r"[|,;/]+", cleaned)
        if part.strip().strip("[](){}'\"`").strip()
    ]


def _unique_non_empty_strings(values: list[str]) -> list[str]:
    seen: set[str] = set()
    results: list[str] = []
    for value in values:
        candidate = value.strip()
        if not candidate or candidate in seen:
            continue
        seen.add(candidate)
        results.append(candidate)
    return results


def _is_record(value: Any) -> bool:
    return isinstance(value, dict)


def _parse_text_values(value: Any, depth: int = 0) -> list[str]:
    if depth > 6 or value is None:
        return []
    if isinstance(value, str):
        return _split_label_text(value)
    if isinstance(value, list):
        values: list[str] = []
        for entry in value:
            values.extend(_parse_text_values(entry, depth + 1))
        return _unique_non_empty_strings(values)
    if not isinstance(value, dict):
        return []

    direct_values: list[str] = []
    for key in ("name", "slug", "title", "value", "label"):
        direct_values.extend(_parse_text_values(value.get(key), depth + 1))
    if direct_values:
        return _unique_non_empty_strings(direct_values)

    nested_values: list[str] = []
    for entry in value.values():
        nested_values.extend(_parse_text_values(entry, depth + 1))
    return _unique_non_empty_strings(nested_values)


def _extract_field_text_values(source: dict[str, Any], keys: tuple[str, ...]) -> list[str]:
    values: list[str] = []
    for key in keys:
        values.extend(_parse_text_values(source.get(key)))
    return _unique_non_empty_strings(values)


def _extract_text_values_by_key_pattern(value: Any, key_pattern: re.Pattern[str], depth: int = 0) -> list[str]:
    if depth > 6 or value is None:
        return []
    if isinstance(value, list):
        values: list[str] = []
        for entry in value:
            values.extend(_extract_text_values_by_key_pattern(entry, key_pattern, depth + 1))
        return _unique_non_empty_strings(values)
    if not isinstance(value, dict):
        return []

    values: list[str] = []
    for key, item_value in value.items():
        if key_pattern.search(key):
            values.extend(_parse_text_values(item_value, depth + 1))
        if isinstance(item_value, (dict, list)):
            values.extend(_extract_text_values_by_key_pattern(item_value, key_pattern, depth + 1))
    return _unique_non_empty_strings(values)


def _parse_corpus_datetime(raw: str) -> datetime | None:
    if not raw:
        return None
    try:
        normalized = raw.strip().replace("Z", "+00:00")
        parsed = datetime.fromisoformat(normalized)
        if parsed.tzinfo is None:
            parsed = parsed.replace(tzinfo=timezone.utc)
        return parsed.astimezone(IST)
    except Exception:
        return None


def _resolve_date_candidate(value: Any) -> str | None:
    if isinstance(value, (int, float)):
        try:
            return datetime.fromtimestamp(float(value), tz=timezone.utc).astimezone(IST).isoformat()
        except Exception:
            return None
    if isinstance(value, str) and value.strip():
        parsed = _parse_corpus_datetime(value)
        if parsed is not None:
            return parsed.isoformat()
    if not isinstance(value, dict):
        return None
    for nested in (
        value.get("date"),
        value.get("datetime"),
        value.get("timestamp"),
        value.get("created_at"),
        value.get("createdAt"),
        value.get("uploaded_at"),
        value.get("uploadedAt"),
        value.get("submitted_at"),
        value.get("submittedAt"),
        value.get("value"),
    ):
        resolved = _resolve_date_candidate(nested)
        if resolved:
            return resolved
    return None


def _parse_uploaded_at(source: dict[str, Any]) -> str | None:
    for candidate in (
        source.get("uploaded_at"),
        source.get("uploadedAt"),
        source.get("created_at"),
        source.get("createdAt"),
        source.get("submitted_at"),
        source.get("submittedAt"),
        source.get("recorded_at"),
        source.get("recordedAt"),
        source.get("date"),
        source.get("datetime"),
        source.get("timestamp"),
    ):
        resolved = _resolve_date_candidate(candidate)
        if resolved:
            return resolved

    for candidate in _extract_text_values_by_key_pattern(
        source,
        re.compile(r"(uploaded|created|submitted|recorded|timestamp|date|datetime)", re.IGNORECASE),
    ):
        resolved = _resolve_date_candidate(candidate)
        if resolved:
            return resolved
    return None


def _pick_string(source: dict[str, Any], keys: tuple[str, ...]) -> str | None:
    for key in keys:
        value = source.get(key)
        if isinstance(value, str) and value.strip():
            return value.strip()
        if isinstance(value, (int, float)):
            return str(value)
    return None


def _normalize_username(value: str | None) -> str:
    return (value or "").strip().lower()


def _category_matches_name(values: list[str], aliases: set[str]) -> bool:
    comparable = _collect_comparable_values(values)
    return bool(comparable & aliases)


def _resolve_runtime_category_aliases(
    corpus_token: str,
) -> tuple[list[str], list[str]]:
    client = _build_corpus_client(corpus_token)
    categories = client.fetch_categories()
    standup_aliases: list[str] = []
    internship_aliases: list[str] = []
    standup_name_aliases = _collect_comparable_values(STANDUP_DEFAULT_ALIASES)
    internship_name_aliases = _collect_comparable_values(INTERNSHIP_DEFAULT_ALIASES)

    for category in categories:
        category_id = _pick_string(category, ("id",))
        category_values = _extract_field_text_values(category, ("name", "title"))

        if _category_matches_name(category_values, standup_name_aliases):
            if category_id:
                standup_aliases.append(category_id)
            standup_aliases.extend(category_values)

        if _category_matches_name(category_values, internship_name_aliases):
            if category_id:
                internship_aliases.append(category_id)
            internship_aliases.extend(category_values)

    return (
        _unique_non_empty_strings(standup_aliases),
        _unique_non_empty_strings(internship_aliases),
    )


def _normalize_audio_record(
    record: dict[str, Any],
    index: int,
    *,
    uploader_username: str | None = None,
) -> dict[str, Any] | None:
    record_id = _pick_string(record, ("id", "_id", "record_id", "recordId", "uuid")) or f"audio-{index + 1}"
    category_values = _extract_field_text_values(record, ("category", "categories"))
    tag_values = _extract_field_text_values(record, ("tag", "tags", "domain", "domains", "label", "labels"))
    contextual_values = _extract_text_values_by_key_pattern(
        record,
        re.compile(r"(category|categories|tag|tags|domain|domains|label|labels)", re.IGNORECASE),
    )
    labels = _unique_non_empty_strings(category_values + tag_values + contextual_values)
    uploaded_at = _parse_uploaded_at(record)
    audio_url = _pick_string(record, ("audio_url", "file_url", "record_url", "url", "audioUrl", "fileUrl", "recordUrl"))
    tagged_usernames = [
        _normalize_username(value)
        for value in _parse_text_values(record.get("tagged_usernames"))
        if _normalize_username(value)
    ]
    normalized_uploader = _normalize_username(
        uploader_username or _pick_string(record, ("username", "corpus_username", "user_username"))
    )

    return {
        "id": record_id,
        "category": category_values[0] if category_values else "",
        "tag": tag_values[0] if tag_values else "",
        "labels": labels,
        "uploaded_at": uploaded_at,
        "audio_url": audio_url,
        "tagged_usernames": _unique_non_empty_strings(tagged_usernames),
        "uploader_username": normalized_uploader,
    }


def _standup_accessible_batches(session: Session, actor: User) -> Sequence[Batch]:
    query = select(Batch).options(selectinload(Batch.teams), selectinload(Batch.users)).order_by(Batch.name)
    batches = session.scalars(query).all()
    if actor.role == "admin":
        return batches
    if actor.role == "mentor":
        allowed_batch_ids = {assignment.batch_id for assignment in actor.mentor_batches}
        return [batch for batch in batches if batch.id in allowed_batch_ids]
    if actor.batch_id:
        return [batch for batch in batches if batch.id == actor.batch_id]
    return []


def _resolve_standup_batch_id(session: Session, actor: User, requested_batch_id: int | None) -> int | None:
    if actor.role == "intern":
        return actor.batch_id

    accessible_batches = _standup_accessible_batches(session, actor)
    accessible_batch_ids = {batch.id for batch in accessible_batches}
    if requested_batch_id is None:
        return accessible_batches[0].id if accessible_batches else None
    if requested_batch_id not in accessible_batch_ids:
        raise ForbiddenError("You do not have access to this batch.")
    return requested_batch_id


def _accessible_users(
    session: Session,
    actor: User,
    *,
    interns_only: bool = False,
    batch_id: int | None = None,
) -> list[User]:
    selected_batch_id = _resolve_standup_batch_id(session, actor, batch_id)
    query = (
        select(User)
        .options(selectinload(User.team), selectinload(User.batch), selectinload(User.mentor_batches))
        .order_by(User.name)
    )
    users = session.scalars(query).all()
    filtered: list[User] = []
    for user in users:
        if interns_only and user.role != "intern":
            continue
        if actor.role == "admin":
            if selected_batch_id is not None and user.batch_id != selected_batch_id:
                continue
            filtered.append(user)
            continue
        if actor.role == "mentor":
            if selected_batch_id is not None and user.batch_id == selected_batch_id:
                filtered.append(user)
            continue
        if user.id == actor.id:
            filtered.append(user)
    return sorted(filtered, key=lambda user: user.name.lower())


def standup_overview(session: Session, actor: User) -> dict[str, Any]:
    batches = _standup_accessible_batches(session, actor)
    users = [user_to_dict(user) for user in _accessible_users(session, actor, interns_only=True)]
    selected_batch_id = _resolve_standup_batch_id(session, actor, None)
    selected_batch = next((batch for batch in batches if batch.id == selected_batch_id), None)
    batch_breakdown = Counter(user.get("batch_name") or "Unassigned" for user in users)
    return {
        "scope": actor.role,
        "actor": user_to_dict(actor),
        "batches": [batch_to_dict(batch) for batch in batches],
        "selected_batch_id": selected_batch_id,
        "selected_batch_name": selected_batch.name if selected_batch else "",
        "summary": {
            "intern_count": len(users),
            "batch_count": len(batches),
        },
        "analytics": {
            "scope": actor.role,
            "batch_breakdown": [
                {"batch_name": name, "intern_count": count} for name, count in sorted(batch_breakdown.items())
            ],
        },
        "users": users,
    }


def _can_access_user(actor: User, target: User) -> bool:
    if actor.role == "admin":
        return True
    if actor.role == "mentor":
        allowed_batch_ids = {assignment.batch_id for assignment in actor.mentor_batches}
        return bool(target.batch_id and target.batch_id in allowed_batch_ids)
    return target.id == actor.id


def _get_accessible_user(session: Session, actor: User, corpus_username: str) -> User:
    target = session.scalar(
        select(User)
        .options(selectinload(User.team), selectinload(User.batch), selectinload(User.mentor_batches))
        .where(User.corpus_username == corpus_username)
    )
    if target is None:
        raise NotFoundError("User not found.")
    if not _can_access_user(actor, target):
        raise ForbiddenError("You do not have access to this user's standup audio.")
    return target


def _build_corpus_client(corpus_token: str) -> CorpusClient:
    client = CorpusClient()
    client.token = corpus_token
    return client


def _resolve_submission_criteria_cached(
    corpus_token: str,
    *,
    snapshot: dict[str, Any] | None = None,
    snapshot_lock: Any | None = None,
) -> tuple[set[str], set[str]]:
    cache = snapshot if snapshot is not None else {}
    lock = snapshot_lock if snapshot_lock is not None else Lock()

    with lock:
        cached = cache.get("criteria_cache")
        if isinstance(cached, dict):
            standup_values = cached.get("standup_aliases")
            internship_values = cached.get("internship_aliases")
            if isinstance(standup_values, list) and isinstance(internship_values, list):
                logger.info("[Standup] Criteria cache hit")
                return set(standup_values), set(internship_values)

    standup_aliases, internship_aliases = _resolve_submission_criteria(corpus_token)
    with lock:
        cache["criteria_cache"] = {
            "standup_aliases": sorted(standup_aliases),
            "internship_aliases": sorted(internship_aliases),
        }
    logger.info("[Standup] Criteria cache miss")
    return standup_aliases, internship_aliases


def _is_audio_record(record: dict[str, Any]) -> bool:
    url = str(record.get("file_url") or "").strip()
    if not url:
        return False
    media_type = str(record.get("media_type") or "").strip().lower()
    if media_type == "audio":
        return True
    ext = os.path.splitext(url.split("?")[0])[1].lower()
    return ext in AUDIO_EXTENSIONS


def _normalize_comparable_value(value: str) -> str:
    return re.sub(r"[^a-z0-9]", "", value.strip().lower())


def _collect_comparable_values(candidates: list[str]) -> set[str]:
    values: set[str] = set()
    for candidate in candidates:
        whole = _normalize_comparable_value(candidate)
        if whole:
            values.add(whole)
        for token in re.split(r"[\s|,;/]+", candidate):
            normalized = _normalize_comparable_value(token)
            if normalized:
                values.add(normalized)
    return values


def _matched_aliases(available: set[str], aliases: set[str]) -> list[str]:
    return [alias for alias in aliases if alias in available]


def _intersect_aliases(left: set[str], right: set[str]) -> set[str]:
    return {alias for alias in left if alias in right}


def _is_opaque_alias(alias: str) -> bool:
    return len(alias) >= 12 and any(char.isdigit() for char in alias)


def _shares_opaque_alias(left_aliases: list[str], right_aliases: list[str]) -> bool:
    right = set(right_aliases)
    return any(alias in right and _is_opaque_alias(alias) for alias in left_aliases)


def _has_distinct_criteria_match(
    available_labels: set[str], standup_aliases: set[str], internship_aliases: set[str]
) -> bool:
    matched_standup_aliases = _matched_aliases(available_labels, standup_aliases)
    matched_internship_aliases = _matched_aliases(available_labels, internship_aliases)
    if not matched_standup_aliases or not matched_internship_aliases:
        return False
    for standup_alias in matched_standup_aliases:
        for internship_alias in matched_internship_aliases:
            if standup_alias != internship_alias:
                return True
    return False


def _has_field_separated_criteria_match(
    category_labels: set[str],
    tag_labels: set[str],
    available_labels: set[str],
    standup_aliases: set[str],
    internship_aliases: set[str],
) -> bool:
    has_loose_standup = len(_matched_aliases(available_labels, standup_aliases)) > 0
    has_loose_internship = len(_matched_aliases(available_labels, internship_aliases)) > 0
    category_shared = _matched_aliases(category_labels, _intersect_aliases(standup_aliases, internship_aliases))
    tag_shared = _matched_aliases(tag_labels, _intersect_aliases(standup_aliases, internship_aliases))
    if not has_loose_standup or not has_loose_internship:
        return False
    return _shares_opaque_alias(category_shared, tag_shared)


def _get_env_aliases(key: str) -> list[str]:
    raw = os.getenv(key, "").strip()
    if not raw:
        return []
    return [token for token in re.split(r"[\s|,;/]+", raw) if token.strip()]


def _resolve_submission_criteria(corpus_token: str) -> tuple[set[str], set[str]]:
    runtime_standup_aliases, runtime_internship_aliases = _resolve_runtime_category_aliases(corpus_token)
    standup_aliases = _collect_comparable_values(
        STANDUP_DEFAULT_ALIASES + runtime_standup_aliases + _get_env_aliases(STANDUP_ALIAS_ENV_KEY)
    )
    internship_aliases = _collect_comparable_values(
        INTERNSHIP_DEFAULT_ALIASES + runtime_internship_aliases + _get_env_aliases(INTERNSHIP_ALIAS_ENV_KEY)
    )
    return standup_aliases, internship_aliases


def _is_valid_standup_submission_audio(
    audio: dict[str, Any], standup_aliases: set[str], internship_aliases: set[str]
) -> bool:
    available_labels = _collect_comparable_values(
        [
            str(audio.get("category") or ""),
            str(audio.get("tag") or ""),
            *[str(label) for label in audio.get("labels") or []],
        ]
    )
    category_labels = _collect_comparable_values([str(audio.get("category") or "")])
    tag_labels = _collect_comparable_values([str(audio.get("tag") or "")])
    return _has_distinct_criteria_match(
        available_labels, standup_aliases, internship_aliases
    ) or _has_field_separated_criteria_match(
        category_labels,
        tag_labels,
        available_labels,
        standup_aliases,
        internship_aliases,
    )


def _get_zoned_parts(timestamp: str) -> tuple[str, int] | None:
    parsed = _parse_corpus_datetime(timestamp)
    if parsed is None:
        return None
    return parsed.date().isoformat(), parsed.hour * 3600 + parsed.minute * 60 + parsed.second


def _default_slot_status(slot: dict[str, Any], target_date_key: str, now: datetime) -> str:
    today_key = now.date().isoformat()
    if target_date_key > today_key:
        return "UPCOMING"
    if target_date_key < today_key:
        return "MISSING"
    now_seconds = now.hour * 3600 + now.minute * 60 + now.second
    return "UPCOMING" if now_seconds < slot["start_minutes"] * 60 else "MISSING"


def _resolve_current_slot(total_seconds: int) -> dict[str, Any] | None:
    current = None
    for slot in STANDUP_SLOT_DEFINITIONS:
        # pyrefly: ignore [unsupported-operation]
        if total_seconds >= slot["start_minutes"] * 60:
            current = slot
            continue
        break
    return current


def _resolve_slot(total_seconds: int, filled_slot_ids: set[str]) -> dict[str, Any] | None:
    current = _resolve_current_slot(total_seconds)
    if current is None:
        return None
    if total_seconds < STANDUP_ACCEPTANCE_START_SECONDS or total_seconds > STANDUP_ACCEPTANCE_END_SECONDS:
        return None
    if current["slot_id"] not in filled_slot_ids:
        return current
    current_index = STANDUP_SLOT_DEFINITIONS.index(current)
    for slot_index in range(current_index - 1, -1, -1):
        slot = STANDUP_SLOT_DEFINITIONS[slot_index]
        if slot["slot_id"] not in filled_slot_ids:
            return slot
    return None


def _resolve_slot_for_timestamp(
    uploaded_at: str | None, target_date_key: str, filled_slot_ids: set[str]
) -> dict[str, Any] | None:
    if not uploaded_at:
        return None
    parts = _get_zoned_parts(uploaded_at)
    if parts is None:
        return None
    date_key, total_seconds = parts
    if date_key != target_date_key:
        return None
    slot = _resolve_slot(total_seconds, filled_slot_ids)
    if slot is None:
        return None
    return {
        "slot": slot,
        "status": "GOOD" if total_seconds <= slot["end_minutes"] * 60 else "DELAYED",
    }


def _build_slot_results(audios: list[dict[str, Any]], target_date_key: str) -> list[dict[str, Any]]:
    now = datetime.now(IST)
    # pyrefly: ignore [bad-assignment]
    results: dict[str, dict[str, Any]] = {
        slot["slot_id"]: {
            "slot_id": slot["slot_id"],
            "label": slot["label"],
            "window_label": slot["window_label"],
            "status": _default_slot_status(slot, target_date_key, now),
        }
        for slot in STANDUP_SLOT_DEFINITIONS
    }

    def sort_key(audio: dict[str, Any]) -> float:
        uploaded_at = audio.get("uploaded_at")
        if not uploaded_at:
            return float("inf")
        parsed = _parse_corpus_datetime(str(uploaded_at))
        return parsed.timestamp() if parsed else float("inf")

    for audio in sorted(audios, key=sort_key):
        filled = {slot_id for slot_id, result in results.items() if result["status"] in {"GOOD", "DELAYED"}}
        matched = _resolve_slot_for_timestamp(audio.get("uploaded_at"), target_date_key, filled)
        if matched is None:
            continue
        slot = matched["slot"]
        results[slot["slot_id"]] = {
            "slot_id": slot["slot_id"],
            "label": slot["label"],
            "window_label": slot["window_label"],
            "status": matched["status"],
            "uploaded_at": audio.get("uploaded_at"),
            "audio_id": audio.get("id"),
        }

    # pyrefly: ignore [bad-index]
    return [results[slot["slot_id"]] for slot in STANDUP_SLOT_DEFINITIONS]


def _count_completed_slots(slot_statuses: list[dict[str, Any]]) -> int:
    return sum(1 for slot in slot_statuses if slot.get("status") in {"GOOD", "DELAYED"})


def _resolve_uploaded_date_key(uploaded_at: str | None) -> str | None:
    if not uploaded_at:
        return None
    parts = _get_zoned_parts(uploaded_at)
    return parts[0] if parts else None


def _is_transient_corpus_error(exc: Exception) -> bool:
    status_code = getattr(getattr(exc, "response", None), "status_code", None)
    if status_code in CORPUS_TRANSIENT_STATUS_CODES:
        return True
    return isinstance(exc, (requests.ConnectionError, requests.Timeout))


def _fetch_normalized_user_audios(
    corpus_token: str,
    corpus_username: str,
) -> list[dict[str, Any]]:
    client = _build_corpus_client(corpus_token)
    last_exc: Exception | None = None
    contributions: list[dict[str, Any]] = []

    for attempt in range(CORPUS_FETCH_MAX_RETRIES + 1):
        try:
            contributions = client.fetch_user_contributions(corpus_username, media_type="audio")
            break
        except Exception as exc:
            last_exc = exc
            if attempt >= CORPUS_FETCH_MAX_RETRIES or not _is_transient_corpus_error(exc):
                raise AppError(
                    f"Unable to load Corpus audio contributions for {corpus_username}: {exc}",
                    status_code=502,
                ) from exc
            time.sleep(0.25 * (attempt + 1))
    else:  # pragma: no cover - loop exits via break or raise
        raise AppError(
            f"Unable to load Corpus audio contributions for {corpus_username}: {last_exc or 'Unknown error'}",
            status_code=502,
        )

    audios: list[dict[str, Any]] = []
    for index, record in enumerate(contributions):
        if not isinstance(record, dict):
            continue
        normalized = client.normalize_contribution(
            record,
            index,
            uploader_username=corpus_username,
        )
        if normalized:
            audios.append(normalized)
    return audios


def _fetch_normalized_user_audios_result(
    corpus_token: str, corpus_username: str
) -> tuple[list[dict[str, Any]], str | None]:
    try:
        return _fetch_normalized_user_audios(corpus_token, corpus_username), None
    except AppError as exc:
        return [], exc.message


def _standup_scope_signature(actor: User, users: list[User]) -> str:
    mentor_batch_ids = sorted(assignment.batch_id for assignment in actor.mentor_batches)
    usernames = sorted(user.corpus_username for user in users if user.corpus_username)
    return "|".join(
        [
            str(actor.id),
            actor.role,
            str(actor.team_id or ""),
            str(actor.batch_id or ""),
            ",".join(str(batch_id) for batch_id in mentor_batch_ids),
            ",".join(usernames),
        ]
    )


def _criteria_signature(standup_aliases: list[str], internship_aliases: list[str]) -> str:
    return "|".join(
        [
            ",".join(sorted(standup_aliases)),
            ",".join(sorted(internship_aliases)),
        ]
    )


def _submission_snapshot_cache_key(date_keys: list[str], criteria_signature: str) -> str:
    ordered_date_keys = sorted(dict.fromkeys(date_keys))
    return f"{criteria_signature}::{'|'.join(ordered_date_keys)}"


def _slice_date_index(
    all_counts_by_intern_by_date: dict[str, dict[str, int]],
    all_audios_by_intern_by_date: dict[str, dict[str, list[dict[str, Any]]]],
    target_date_keys: set[str],
) -> tuple[
    dict[str, dict[str, int]],
    dict[str, dict[str, list[dict[str, Any]]]],
]:
    counts_by_intern_by_date: dict[str, dict[str, int]] = {}
    audios_by_intern_by_date: dict[str, dict[str, list[dict[str, Any]]]] = {}

    for corpus_username, date_counts in all_counts_by_intern_by_date.items():
        counts_by_intern_by_date[corpus_username] = {
            date_key: count for date_key, count in date_counts.items() if date_key in target_date_keys
        }

    for corpus_username, date_audios in all_audios_by_intern_by_date.items():
        audios_by_intern_by_date[corpus_username] = {
            date_key: audios for date_key, audios in date_audios.items() if date_key in target_date_keys
        }

    return counts_by_intern_by_date, audios_by_intern_by_date


def _build_full_submission_index(
    accessible_users: list[User],
    cached_audios_by_user: dict[str, list[dict[str, Any]]],
    standup_aliases: set[str],
    internship_aliases: set[str],
) -> tuple[
    dict[str, dict[str, int]],
    dict[str, dict[str, list[dict[str, Any]]]],
]:
    roster_usernames = {
        _normalize_username(user.corpus_username): user for user in accessible_users if user.corpus_username
    }
    counts_by_intern_by_date: dict[str, dict[str, int]] = {username: {} for username in roster_usernames}
    audios_by_intern_by_date: dict[str, dict[str, list[dict[str, Any]]]] = {
        username: {} for username in roster_usernames
    }
    counted_record_ids_by_username: dict[str, set[str]] = {username: set() for username in roster_usernames}

    for uploader_username, audios in cached_audios_by_user.items():
        normalized_uploader = _normalize_username(uploader_username)
        for audio in audios:
            if not _is_valid_standup_submission_audio(audio, standup_aliases, internship_aliases):
                continue
            uploaded_date_key = _resolve_uploaded_date_key(audio.get("uploaded_at"))
            if not uploaded_date_key:
                continue

            record_id = audio.get("id") or ""

            covered_usernames = {
                normalized_uploader,
                *[
                    _normalize_username(value)
                    for value in audio.get("tagged_usernames", [])
                    if _normalize_username(value)
                ],
            }
            for covered_username in covered_usernames:
                if covered_username not in roster_usernames:
                    continue
                if record_id and record_id in counted_record_ids_by_username.get(covered_username, set()):
                    continue
                if record_id:
                    counted_record_ids_by_username.setdefault(covered_username, set()).add(record_id)
                date_counts = counts_by_intern_by_date.setdefault(covered_username, {})
                date_audios = audios_by_intern_by_date.setdefault(covered_username, {})
                date_counts[uploaded_date_key] = date_counts.get(uploaded_date_key, 0) + 1
                date_audios.setdefault(uploaded_date_key, []).append(audio)

    return counts_by_intern_by_date, audios_by_intern_by_date


def _load_cached_user_audios(
    session: Session,
    actor: User,
    corpus_token: str,
    users: list[User],
    *,
    scope_users: list[User] | None = None,
    snapshot: dict[str, Any] | None = None,
    snapshot_lock: Any | None = None,
) -> tuple[dict[str, list[dict[str, Any]]], dict[str, dict[str, Any]], dict[str, int]]:
    scope_users = scope_users or _accessible_users(session, actor, interns_only=True)
    scope_signature = _standup_scope_signature(actor, scope_users)
    cache = snapshot if snapshot is not None else {}
    lock = snapshot_lock if snapshot_lock is not None else Lock()

    with lock:
        if cache.get("scope_signature") != scope_signature:
            cache.clear()
            cache["scope_signature"] = scope_signature
            cache["audios_by_user"] = {}
            cache["audio_fetch_meta_by_user"] = {}

        cached_audios = cache.setdefault("audios_by_user", {})
        cached_audio_meta = cache.setdefault("audio_fetch_meta_by_user", {})
        usernames = [user.corpus_username for user in users if user.corpus_username]
        missing_usernames = [username for username in usernames if username not in cached_audios]
        fetch_errors: dict[str, str] = {}
        reused_count = len(usernames) - len(missing_usernames)
        fetched_count = 0
        started_at = time.monotonic()
        worker_count = 0

        if missing_usernames:
            worker_count = min(CORPUS_FETCH_WORKERS, len(missing_usernames))
            with ThreadPoolExecutor(max_workers=worker_count) as executor:
                futures = {
                    executor.submit(
                        _fetch_normalized_user_audios_result,
                        corpus_token,
                        username,
                    ): username
                    for username in missing_usernames
                }
                for future in as_completed(futures):
                    username = futures[future]
                    audios, fetch_error = future.result()
                    if fetch_error:
                        fetch_errors[username] = fetch_error
                        continue
                    cached_audios[username] = audios
                    cached_audio_meta[username] = {
                        "fetched_at": time.time(),
                        "audio_count": len(audios),
                    }
                    fetched_count += 1

        audios_by_user = {username: cached_audios.get(username, []) for username in usernames}
        fetch_meta_by_user = {
            username: {
                "fetch_status": "error" if username in fetch_errors else "ok",
                "fetch_error": fetch_errors.get(username),
            }
            for username in usernames
        }
        stats = {
            "requested_count": len(usernames),
            "fetched_count": fetched_count,
            "reused_count": reused_count,
            "failed_count": len(fetch_errors),
        }
        logger.info(
            "[Standup] Audio cache users=%d fetched=%d reused=%d failed=%d workers=%d fetch_time=%.2fs",
            len(usernames),
            fetched_count,
            reused_count,
            len(fetch_errors),
            worker_count,
            time.monotonic() - started_at,
        )
        return audios_by_user, fetch_meta_by_user, stats


def get_user_audios(
    session: Session,
    actor: User,
    corpus_token: str,
    corpus_username: str,
    *,
    snapshot: dict[str, Any] | None = None,
    snapshot_lock: Any | None = None,
) -> list[dict[str, Any]]:
    target = _get_accessible_user(session, actor, corpus_username)
    audios_by_user, fetch_meta_by_user, _ = _load_cached_user_audios(
        session,
        actor,
        corpus_token,
        [target],
        snapshot=snapshot,
        snapshot_lock=snapshot_lock,
    )
    fetch_error = fetch_meta_by_user[target.corpus_username].get("fetch_error")
    if fetch_error:
        raise AppError(str(fetch_error), status_code=502)
    return audios_by_user.get(target.corpus_username, [])


def get_record_url(corpus_token: str, record_id: str) -> dict[str, Any]:
    normalized_record_id = record_id.strip()
    if not normalized_record_id:
        raise NotFoundError("Record id is required.")
    client = _build_corpus_client(corpus_token)
    try:
        url = client.fetch_record_url(normalized_record_id)
    except Exception as exc:
        raise AppError(
            f"Unable to resolve Corpus record URL for {normalized_record_id}: {exc}",
            status_code=502,
        ) from exc
    return {"record_id": normalized_record_id, "url": url}


def verify_user_standup(
    session: Session,
    actor: User,
    corpus_token: str,
    corpus_username: str,
    date_key: str,
    *,
    snapshot: dict[str, Any] | None = None,
    snapshot_lock: Any | None = None,
) -> dict[str, Any]:
    target = _get_accessible_user(session, actor, corpus_username)
    checked_date = _date_key(_parse_date_key(date_key))
    counts_by_intern_by_date, audios_by_intern_by_date, fetch_meta_by_intern, _ = _build_submission_snapshot(
        session,
        actor,
        corpus_token,
        [checked_date],
        snapshot=snapshot,
        snapshot_lock=snapshot_lock,
    )
    normalized_username = _normalize_username(target.corpus_username)
    fetch_error = fetch_meta_by_intern.get(normalized_username, {}).get("fetch_error")
    if fetch_error:
        raise AppError(str(fetch_error), status_code=502)
    audios = audios_by_intern_by_date.get(normalized_username, {}).get(checked_date, [])
    slot_statuses = _build_slot_results(audios, checked_date)
    valid_count = _count_completed_slots(slot_statuses)
    return {
        "intern_id": normalized_username,
        "intern_name": target.name,
        "checked_date": checked_date,
        "valid_count": valid_count,
        "status": "COMPLETED" if valid_count > 0 else "PENDING",
        "slot_statuses": slot_statuses,
        "audios": audios,
    }


def _build_contributor_details(
    team: Team, date_key: str, counts_by_intern_by_date: dict[str, dict[str, int]]
) -> list[dict[str, Any]]:
    details: list[dict[str, Any]] = []
    for member in sorted(team.members, key=lambda item: item.name.lower()):
        intern_id = member.corpus_username
        upload_count = counts_by_intern_by_date.get(intern_id, {}).get(date_key, 0)
        if upload_count <= 0:
            continue
        details.append({"intern_id": intern_id, "intern_name": member.name, "upload_count": upload_count})
    details.sort(key=lambda item: item["upload_count"], reverse=True)
    return details


def _build_submission_snapshot(
    session: Session,
    actor: User,
    corpus_token: str,
    date_keys: list[str],
    *,
    snapshot: dict[str, Any] | None = None,
    snapshot_lock: Any | None = None,
) -> tuple[
    dict[str, dict[str, int]],
    dict[str, dict[str, list[dict[str, Any]]]],
    dict[str, dict[str, Any]],
    dict[str, Any],
]:
    target_date_keys = set(date_keys)
    standup_aliases, internship_aliases = _resolve_submission_criteria_cached(
        corpus_token,
        snapshot=snapshot,
        snapshot_lock=snapshot_lock,
    )
    # pyrefly: ignore [bad-argument-type]
    criteria_signature = _criteria_signature(standup_aliases, internship_aliases)
    counts_by_intern_by_date: dict[str, dict[str, int]] = {}
    audios_by_intern_by_date: dict[str, dict[str, list[dict[str, Any]]]] = {}
    fetch_meta_by_intern: dict[str, dict[str, Any]] = {}
    accessible_users = _accessible_users(session, actor, interns_only=True)
    cache = snapshot if snapshot is not None else {}
    lock = snapshot_lock if snapshot_lock is not None else Lock()

    cached_audios_by_user, fetch_meta_by_intern, audio_cache_stats = _load_cached_user_audios(
        session,
        actor,
        corpus_token,
        accessible_users,
        scope_users=accessible_users,
        snapshot=cache,
        snapshot_lock=lock,
    )

    scope_signature = cache.get("scope_signature") or _standup_scope_signature(actor, accessible_users)
    snapshot_key = _submission_snapshot_cache_key(list(target_date_keys), criteria_signature)

    with lock:
        submission_index = cache.get("submission_index")
        if (
            isinstance(submission_index, dict)
            and submission_index.get("scope_signature") == scope_signature
            and submission_index.get("criteria_signature") == criteria_signature
        ):
            cached_counts = submission_index.get("counts_by_intern_by_date")
            cached_audios = submission_index.get("audios_by_intern_by_date")
            if isinstance(cached_counts, dict) and isinstance(cached_audios, dict):
                sliced_counts, sliced_audios = _slice_date_index(
                    cached_counts,
                    cached_audios,
                    target_date_keys,
                )
                return (
                    sliced_counts,
                    sliced_audios,
                    fetch_meta_by_intern,
                    {
                        "snapshot_source": "cache",
                        "verification_source": "date_cache",
                        "scoped_intern_count": len([user for user in accessible_users if user.corpus_username]),
                        "fetched_intern_count": 0,
                        "reused_intern_count": len([user for user in accessible_users if user.corpus_username]),
                        "failed_intern_count": sum(
                            1
                            for meta in fetch_meta_by_intern.values()
                            if isinstance(meta, dict) and meta.get("fetch_status") == "error"
                        ),
                    },
                )

        submission_snapshots = cache.setdefault("submission_snapshots", {})
        cached_snapshot = submission_snapshots.get(snapshot_key)
        if (
            isinstance(cached_snapshot, dict)
            and cached_snapshot.get("scope_signature") == scope_signature
            and cached_snapshot.get("criteria_signature") == criteria_signature
        ):
            cached_fetch_meta = cached_snapshot.get("fetch_meta_by_intern", {})
            if isinstance(cached_fetch_meta, dict):
                # Failed interns are intentionally not cached as final truth.
                if not any(
                    isinstance(meta, dict) and meta.get("fetch_status") == "error"
                    for meta in cached_fetch_meta.values()
                ):
                    return (
                        cached_snapshot.get("counts_by_intern_by_date", {}),
                        cached_snapshot.get("audios_by_intern_by_date", {}),
                        cached_fetch_meta,
                        {
                            "snapshot_source": "cache",
                            "verification_source": "snapshot_cache",
                            "scoped_intern_count": len([user for user in accessible_users if user.corpus_username]),
                            "fetched_intern_count": 0,
                            "reused_intern_count": len([user for user in accessible_users if user.corpus_username]),
                            "failed_intern_count": sum(
                                1
                                for meta in cached_fetch_meta.values()
                                if isinstance(meta, dict) and meta.get("fetch_status") == "error"
                            ),
                        },
                    )

    all_counts_by_intern_by_date, all_audios_by_intern_by_date = _build_full_submission_index(
        accessible_users,
        cached_audios_by_user,
        standup_aliases,
        internship_aliases,
    )
    counts_by_intern_by_date, audios_by_intern_by_date = _slice_date_index(
        all_counts_by_intern_by_date,
        all_audios_by_intern_by_date,
        target_date_keys,
    )

    snapshot_payload = {
        "scope_signature": scope_signature,
        "criteria_signature": criteria_signature,
        "counts_by_intern_by_date": counts_by_intern_by_date,
        "audios_by_intern_by_date": audios_by_intern_by_date,
        "fetch_meta_by_intern": fetch_meta_by_intern,
    }

    with lock:
        if audio_cache_stats["failed_count"] == 0:
            cache["submission_index"] = {
                "scope_signature": scope_signature,
                "criteria_signature": criteria_signature,
                "counts_by_intern_by_date": all_counts_by_intern_by_date,
                "audios_by_intern_by_date": all_audios_by_intern_by_date,
            }
        cache.setdefault("submission_snapshots", {})[snapshot_key] = snapshot_payload

    return (
        counts_by_intern_by_date,
        audios_by_intern_by_date,
        fetch_meta_by_intern,
        {
            "snapshot_source": "rebuilt",
            "verification_source": "rebuilt_from_audio_cache",
            "scoped_intern_count": audio_cache_stats["requested_count"],
            "fetched_intern_count": audio_cache_stats["fetched_count"],
            "reused_intern_count": audio_cache_stats["reused_count"],
            "failed_intern_count": audio_cache_stats["failed_count"],
        },
    )


def _summarize_snapshot_warnings(fetch_meta_by_intern: dict[str, dict[str, Any]]) -> tuple[bool, list[str]]:
    warnings = [
        str(meta.get("fetch_error"))
        for meta in fetch_meta_by_intern.values()
        if meta.get("fetch_status") == "error" and meta.get("fetch_error")
    ]
    return bool(warnings), warnings


def _collect_team_audios_for_date(
    team: Team, date_key: str, audios_by_intern_by_date: dict[str, dict[str, list[dict[str, Any]]]]
) -> list[dict[str, Any]]:
    audios: list[dict[str, Any]] = []
    for member in team.members:
        audios.extend(audios_by_intern_by_date.get(member.corpus_username, {}).get(date_key, []))
    return audios


def _serialize_intern_daily_status(
    user: User,
    date_key: str,
    audios_by_intern_by_date: dict[str, dict[str, list[dict[str, Any]]]],
    fetch_meta_by_intern: dict[str, dict[str, Any]],
) -> dict[str, Any]:
    corpus_username = _normalize_username(user.corpus_username)
    member_audios = audios_by_intern_by_date.get(corpus_username, {}).get(date_key, [])
    slot_statuses = _build_slot_results(member_audios, date_key)
    valid_count = _count_completed_slots(slot_statuses)
    fetch_meta = fetch_meta_by_intern.get(corpus_username, {})
    return {
        "intern_id": corpus_username,
        "intern_name": user.name,
        "batch_id": user.batch_id,
        "batch_name": user.batch.name if user.batch else "",
        "date": date_key,
        "valid_count": valid_count,
        "status": "COMPLETED" if valid_count > 0 else "PENDING",
        "checked_date": date_key,
        "slot_statuses": slot_statuses,
        "audios": member_audios,
        "fetch_status": fetch_meta.get("fetch_status", "ok"),
        "fetch_error": fetch_meta.get("fetch_error"),
    }


def _serialize_intern_weekly_status(
    user: User,
    week_date_keys: list[str],
    audios_by_intern_by_date: dict[str, dict[str, list[dict[str, Any]]]],
) -> dict[str, Any]:
    corpus_username = _normalize_username(user.corpus_username)
    day_statuses: list[dict[str, Any]] = []
    for date_key in week_date_keys:
        member_audios = audios_by_intern_by_date.get(corpus_username, {}).get(date_key, [])
        slot_statuses = _build_slot_results(member_audios, date_key)
        valid_count = _count_completed_slots(slot_statuses)
        remaining = max(REQUIRED_STANDUP_COUNT - valid_count, 0)
        day_statuses.append(
            {
                "date_key": date_key,
                "day_label": datetime.fromisoformat(date_key).strftime("%a"),
                "full_date_label": datetime.fromisoformat(date_key).strftime("%b %d"),
                "valid_count": valid_count,
                "required_standup_count": REQUIRED_STANDUP_COUNT,
                "remaining_standup_count": remaining,
                "is_completed": valid_count > 0,
                "slot_statuses": slot_statuses,
            }
        )

    pending_day_details = [
        f"{day['day_label']} ({day['remaining_standup_count']} Pending)"
        for day in day_statuses
        if not day["is_completed"]
    ]
    return {
        "intern_id": corpus_username,
        "intern_name": user.name,
        "batch_id": user.batch_id,
        "batch_name": user.batch.name if user.batch else "",
        "day_statuses": day_statuses,
        "completed_days_count": sum(1 for day in day_statuses if day["is_completed"]),
        "pending_day_details": pending_day_details,
        "total_remaining_standups": sum(day["remaining_standup_count"] for day in day_statuses),
    }


def _serialize_intern_analytics_row(
    user: User,
    date_keys: list[str],
    audios_by_intern_by_date: dict[str, dict[str, list[dict[str, Any]]]],
) -> tuple[dict[str, Any], dict[str, int]]:
    corpus_username = _normalize_username(user.corpus_username)
    total_good = 0
    total_delayed = 0
    total_missing = 0
    daily_totals: dict[str, int] = {}
    for date_key in date_keys:
        member_audios = audios_by_intern_by_date.get(corpus_username, {}).get(date_key, [])
        slot_statuses = _build_slot_results(member_audios, date_key)
        total = _count_completed_slots(slot_statuses)
        daily_totals[date_key] = min(total, REQUIRED_STANDUP_COUNT)
        date_good = 0
        date_delayed = 0
        for slot in slot_statuses:
            status = slot.get("status")
            if status == "GOOD":
                date_good += 1
            elif status == "DELAYED":
                date_delayed += 1
        date_missing = len(slot_statuses) - date_good - date_delayed
        total_good += date_good
        total_delayed += date_delayed
        total_missing += date_missing

    return (
        {
            "intern_id": corpus_username,
            "intern_name": user.name,
            "batch_id": user.batch_id,
            "batch_name": user.batch.name if user.batch else "",
            "good_count": total_good,
            "delayed_count": total_delayed,
            "missing_count": total_missing,
            "upload_count": total_good + total_delayed,
            "score": total_good * 2 + total_delayed,
            "daily_totals": daily_totals,
        },
        daily_totals,
    )


def _align_selected_date_analytics_total(
    user: User,
    selected_date_key: str,
    row: dict[str, Any],
    daily_totals: dict[str, int],
    audios_by_intern_by_date: dict[str, dict[str, list[dict[str, Any]]]],
    fetch_meta_by_intern: dict[str, dict[str, Any]],
) -> tuple[dict[str, Any], dict[str, int]]:
    """Keep analytics selected-day totals aligned with the daily-status contract.

    Analytics is a range view, but the selected day should always agree with
    daily status for the same user and scope. If a future code path diverges,
    correct the selected-day total here and log it.
    """
    selected_day = _serialize_intern_daily_status(
        user,
        selected_date_key,
        audios_by_intern_by_date,
        fetch_meta_by_intern,
    )
    selected_total = selected_day["valid_count"]
    existing_total = daily_totals.get(selected_date_key, 0)
    if existing_total != selected_total:
        logger.warning(
            "[Standup] Selected-day analytics mismatch user=%s date=%s analytics=%s daily=%s; correcting analytics total",
            _normalize_username(user.corpus_username),
            selected_date_key,
            existing_total,
            selected_total,
        )
        daily_totals[selected_date_key] = selected_total
    return row, daily_totals


def _serialize_team_daily_status(
    team: Team,
    date_key: str,
    counts_by_intern_by_date: dict[str, dict[str, int]],
    audios_by_intern_by_date: dict[str, dict[str, list[dict[str, Any]]]],
    fetch_meta_by_intern: dict[str, dict[str, Any]],
) -> dict[str, Any]:
    slot_statuses = _build_slot_results(
        _collect_team_audios_for_date(team, date_key, audios_by_intern_by_date), date_key
    )
    total_standup_count = _count_completed_slots(slot_statuses)
    contributor_details = _build_contributor_details(team, date_key, counts_by_intern_by_date)
    interns = []
    for member in sorted(team.members, key=lambda item: item.name.lower()):
        member_audios = audios_by_intern_by_date.get(member.corpus_username, {}).get(date_key, [])
        member_slot_statuses = _build_slot_results(member_audios, date_key)
        valid_count = _count_completed_slots(member_slot_statuses)
        fetch_meta = fetch_meta_by_intern.get(member.corpus_username, {})
        interns.append(
            {
                "intern_id": member.corpus_username,
                "intern_name": member.name,
                "valid_count": valid_count,
                "status": "COMPLETED" if valid_count > 0 else "PENDING",
                "checked_date": date_key,
                "slot_statuses": member_slot_statuses,
                "audios": member_audios,
                "fetch_status": fetch_meta.get("fetch_status", "ok"),
                "fetch_error": fetch_meta.get("fetch_error"),
            }
        )
    return {
        "team_id": str(team.id),
        "team_name": team.name,
        "date": date_key,
        "required_standup_count": REQUIRED_STANDUP_COUNT,
        "standup_count": min(total_standup_count, REQUIRED_STANDUP_COUNT),
        "remaining_standup_count": max(REQUIRED_STANDUP_COUNT - total_standup_count, 0),
        "is_completed": total_standup_count >= REQUIRED_STANDUP_COUNT,
        "slot_statuses": slot_statuses,
        "contributor_details": contributor_details,
        "interns": interns,
    }


def get_daily_team_status(
    session: Session,
    actor: User,
    corpus_token: str,
    date_key: str,
    *,
    batch_id: int | None = None,
    snapshot: dict[str, Any] | None = None,
    snapshot_lock: Any | None = None,
) -> dict[str, Any]:
    checked_date = _date_key(_parse_date_key(date_key))
    selected_batch_id = _resolve_standup_batch_id(session, actor, batch_id)
    interns = _accessible_users(session, actor, interns_only=True, batch_id=selected_batch_id)
    logger.info(
        "[Standup] Daily status start actor=%s role=%s date=%s intern_count=%d",
        actor.corpus_username or actor.id,
        actor.role,
        checked_date,
        len(interns),
    )
    counts_by_intern_by_date, audios_by_intern_by_date, fetch_meta_by_intern, snapshot_meta = (
        _build_submission_snapshot(
            session,
            actor,
            corpus_token,
            [checked_date],
            snapshot=snapshot,
            snapshot_lock=snapshot_lock,
        )
    )
    partial, warnings = _summarize_snapshot_warnings(fetch_meta_by_intern)
    intern_rows = [
        _serialize_intern_daily_status(
            user,
            checked_date,
            audios_by_intern_by_date,
            fetch_meta_by_intern,
        )
        for user in interns
        if user.corpus_username
    ]
    logger.info(
        "[Standup] Daily status ready actor=%s date=%s source=%s verification=%s scoped_interns=%d fetched=%d reused=%d failed=%d partial=%s",
        actor.corpus_username or actor.id,
        checked_date,
        snapshot_meta["snapshot_source"],
        snapshot_meta["verification_source"],
        snapshot_meta["scoped_intern_count"],
        snapshot_meta["fetched_intern_count"],
        snapshot_meta["reused_intern_count"],
        snapshot_meta["failed_intern_count"],
        partial,
    )
    return {
        "date": checked_date,
        "batch_id": selected_batch_id,
        "interns": intern_rows,
        "partial": partial,
        "warnings": warnings,
        "snapshot_source": snapshot_meta["snapshot_source"],
        "verification_source": snapshot_meta["verification_source"],
        "scoped_intern_count": snapshot_meta["scoped_intern_count"],
        "fetched_intern_count": snapshot_meta["fetched_intern_count"],
        "reused_intern_count": snapshot_meta["reused_intern_count"],
        "failed_intern_count": snapshot_meta["failed_intern_count"],
    }


def get_weekly_team_status(
    session: Session,
    actor: User,
    corpus_token: str,
    anchor_date_key: str,
    *,
    batch_id: int | None = None,
    snapshot: dict[str, Any] | None = None,
    snapshot_lock: Any | None = None,
) -> dict[str, Any]:
    checked_date = _date_key(_parse_date_key(anchor_date_key))
    week_date_keys = _week_date_keys(checked_date)
    selected_batch_id = _resolve_standup_batch_id(session, actor, batch_id)
    interns = _accessible_users(session, actor, interns_only=True, batch_id=selected_batch_id)
    logger.info(
        "[Standup] Weekly status start actor=%s role=%s anchor_date=%s intern_count=%d",
        actor.corpus_username or actor.id,
        actor.role,
        checked_date,
        len(interns),
    )
    counts_by_intern_by_date, audios_by_intern_by_date, fetch_meta_by_intern, snapshot_meta = (
        _build_submission_snapshot(
            session,
            actor,
            corpus_token,
            week_date_keys,
            snapshot=snapshot,
            snapshot_lock=snapshot_lock,
        )
    )
    partial, warnings = _summarize_snapshot_warnings(fetch_meta_by_intern)
    rows = [
        _serialize_intern_weekly_status(
            user,
            week_date_keys,
            audios_by_intern_by_date,
        )
        for user in interns
        if user.corpus_username
    ]
    logger.info(
        "[Standup] Weekly status ready actor=%s anchor_date=%s source=%s verification=%s scoped_interns=%d fetched=%d reused=%d failed=%d partial=%s",
        actor.corpus_username or actor.id,
        checked_date,
        snapshot_meta["snapshot_source"],
        snapshot_meta["verification_source"],
        snapshot_meta["scoped_intern_count"],
        snapshot_meta["fetched_intern_count"],
        snapshot_meta["reused_intern_count"],
        snapshot_meta["failed_intern_count"],
        partial,
    )
    return {
        "anchor_date": checked_date,
        "batch_id": selected_batch_id,
        "week_dates": week_date_keys,
        "interns": rows,
        "partial": partial,
        "warnings": warnings,
        "snapshot_source": snapshot_meta["snapshot_source"],
        "verification_source": snapshot_meta["verification_source"],
        "scoped_intern_count": snapshot_meta["scoped_intern_count"],
        "fetched_intern_count": snapshot_meta["fetched_intern_count"],
        "reused_intern_count": snapshot_meta["reused_intern_count"],
        "failed_intern_count": snapshot_meta["failed_intern_count"],
    }


def get_standup_analytics(
    session: Session,
    actor: User,
    corpus_token: str,
    start_date_key: str,
    end_date_key: str,
    *,
    batch_id: int | None = None,
    snapshot: dict[str, Any] | None = None,
    snapshot_lock: Any | None = None,
) -> dict[str, Any]:
    start_date = _parse_date_key(start_date_key)
    end_date = _parse_date_key(end_date_key)
    if start_date > end_date:
        raise AppError("start must be on or before end.", status_code=400)
    date_keys: list[str] = []
    cursor = start_date
    while cursor <= end_date:
        date_keys.append(_date_key(cursor))
        cursor += timedelta(days=1)

    selected_batch_id = _resolve_standup_batch_id(session, actor, batch_id)
    interns = _accessible_users(session, actor, interns_only=True, batch_id=selected_batch_id)
    logger.info(
        "[Standup] Analytics start actor=%s role=%s start=%s end=%s intern_count=%d",
        actor.corpus_username or actor.id,
        actor.role,
        start_date_key,
        end_date_key,
        len(interns),
    )
    counts_by_intern_by_date, audios_by_intern_by_date, fetch_meta_by_intern, snapshot_meta = (
        _build_submission_snapshot(
            session,
            actor,
            corpus_token,
            date_keys,
            snapshot=snapshot,
            snapshot_lock=snapshot_lock,
        )
    )
    partial, warnings = _summarize_snapshot_warnings(fetch_meta_by_intern)
    intern_daily_totals: dict[str, dict[str, int]] = {}
    rows: list[dict[str, Any]] = []
    selected_date_key = _date_key(end_date)

    for user in interns:
        if not user.corpus_username:
            continue
        row, daily_totals = _serialize_intern_analytics_row(
            user,
            date_keys,
            audios_by_intern_by_date,
        )
        row, daily_totals = _align_selected_date_analytics_total(
            user,
            selected_date_key,
            row,
            daily_totals,
            audios_by_intern_by_date,
            fetch_meta_by_intern,
        )
        rows.append(row)
        intern_daily_totals[_normalize_username(user.corpus_username)] = daily_totals

    logger.info(
        "[Standup] Analytics ready actor=%s start=%s end=%s source=%s verification=%s scoped_interns=%d fetched=%d reused=%d failed=%d partial=%s",
        actor.corpus_username or actor.id,
        start_date_key,
        end_date_key,
        snapshot_meta["snapshot_source"],
        snapshot_meta["verification_source"],
        snapshot_meta["scoped_intern_count"],
        snapshot_meta["fetched_intern_count"],
        snapshot_meta["reused_intern_count"],
        snapshot_meta["failed_intern_count"],
        partial,
    )
    return {
        "start": _date_key(start_date),
        "end": _date_key(end_date),
        "batch_id": selected_batch_id,
        "date_keys": date_keys,
        "interns": rows,
        "intern_daily_totals": intern_daily_totals,
        "partial": partial,
        "warnings": warnings,
        "snapshot_source": snapshot_meta["snapshot_source"],
        "verification_source": snapshot_meta["verification_source"],
        "scoped_intern_count": snapshot_meta["scoped_intern_count"],
        "fetched_intern_count": snapshot_meta["fetched_intern_count"],
        "reused_intern_count": snapshot_meta["reused_intern_count"],
        "failed_intern_count": snapshot_meta["failed_intern_count"],
    }


def search_standup_users(session: Session, actor: User, query: str) -> dict[str, Any]:
    trimmed = query.strip().lower()
    if not trimmed:
        return {"users": []}
    users = _accessible_users(session, actor, interns_only=True)
    filtered = []
    for user in users:
        haystack = " ".join(
            [
                user.name or "",
                user.corpus_username or "",
                user.email or "",
                user.gitlab_username or "",
                user.global_username or "",
            ]
        ).lower()
        if trimmed in haystack:
            filtered.append(user_to_dict(user))
    return {"users": filtered}


def search_taggable_interns(session: Session, query: str, limit: int = 20) -> dict[str, Any]:
    """Search all interns across all batches for standup tagging.

    Returns a compact payload with fields needed by the upload-form dropdown.
    Unlike ``search_standup_users``, this function is intentionally
    cross-batch — no mentor scoping is applied.
    """
    trimmed = query.strip()
    if not trimmed:
        return {"users": []}

    pattern = f"%{trimmed}%"
    stmt = (
        select(User)
        .where(
            User.role == "intern",
            User.corpus_username.isnot(None),
            User.corpus_username != "",
            or_(
                User.name.ilike(pattern),
                User.corpus_username.ilike(pattern),
                User.email.ilike(pattern),
            ),
        )
        .order_by(User.name)
        .limit(limit)
    )
    users = session.scalars(stmt).all()

    return {
        "users": [
            {
                "id": u.id,
                "name": u.name,
                "corpus_username": u.corpus_username,
                "email": u.email or "",
                "batch_name": u.batch.name if u.batch else "",
                "team_name": u.team.name if u.team else "",
            }
            for u in users
        ]
    }


# ── Miss streak tracking ──────────────────────────────────────────────────────


def _compute_intern_streak_stats(
    corpus_username: str,
    date_keys: list[str],
    counts_by_intern_by_date: dict[str, dict[str, int]],
) -> dict[str, Any]:
    """Compute miss streak and totals for a single intern over the given date range."""
    username_counts = counts_by_intern_by_date.get(corpus_username, {})

    submitted_days = 0
    missed_days = 0
    total_days = 0

    for dk in date_keys:
        count = username_counts.get(dk, 0)
        total_days += 1
        if count > 0:
            submitted_days += 1
        else:
            missed_days += 1

    # Current miss streak: count consecutive missed days from today backwards
    current_streak = 0
    for dk in reversed(date_keys):
        count = username_counts.get(dk, 0)
        if count == 0:
            current_streak += 1
        else:
            break

    # Longest miss streak in the entire range
    longest_streak = 0
    streak = 0
    for dk in date_keys:
        count = username_counts.get(dk, 0)
        if count == 0:
            streak += 1
            longest_streak = max(longest_streak, streak)
        else:
            streak = 0

    return {
        "corpus_username": corpus_username,
        "current_miss_streak": current_streak,
        "longest_miss_streak": longest_streak,
        "total_days": total_days,
        "submitted_days": submitted_days,
        "missed_days": missed_days,
        "at_risk": current_streak >= STANDUP_MISS_STREAK_THRESHOLD,
    }


def get_standup_streaks(
    session: Session,
    actor: User,
    corpus_token: str,
    *,
    batch_id: int | None = None,
    snapshot: dict[str, Any] | None = None,
    snapshot_lock: Any | None = None,
) -> dict[str, Any]:
    """Return miss streak stats and at-risk interns for the current batch.

    The streak is computed over the batch period (start_date → today).
    Interns whose current miss streak meets or exceeds the configurable
    ``STANDUP_MISS_STREAK_THRESHOLD`` are flagged as at-risk.
    """
    selected_batch_id = _resolve_standup_batch_id(session, actor, batch_id)
    interns = _accessible_users(session, actor, interns_only=True, batch_id=selected_batch_id)

    # Determine the date range: batch start → today
    batch = None
    if selected_batch_id is not None:
        batch = session.get(Batch, selected_batch_id)

    today = datetime.now(IST).date()
    if batch and batch.start_date:
        try:
            range_start = date.fromisoformat(batch.start_date)
        except ValueError:
            range_start = today - timedelta(days=29)
    else:
        range_start = today - timedelta(days=29)

    if range_start > today:
        range_start = today

    date_keys: list[str] = []
    cursor = range_start
    while cursor <= today:
        date_keys.append(_date_key(cursor))
        cursor += timedelta(days=1)

    counts_by_intern_by_date, audios_by_intern_by_date, fetch_meta_by_intern, snapshot_meta = (
        _build_submission_snapshot(
            session,
            actor,
            corpus_token,
            date_keys,
            snapshot=snapshot,
            snapshot_lock=snapshot_lock,
        )
    )
    partial, warnings = _summarize_snapshot_warnings(fetch_meta_by_intern)

    streak_rows: list[dict[str, Any]] = []
    at_risk_interns: list[dict[str, Any]] = []

    for user in interns:
        if not user.corpus_username:
            continue
        username = _normalize_username(user.corpus_username)
        stats = _compute_intern_streak_stats(username, date_keys, counts_by_intern_by_date)
        stats["intern_name"] = user.name
        stats["batch_id"] = user.batch_id
        stats["batch_name"] = user.batch.name if user.batch else ""
        streak_rows.append(stats)
        if stats["at_risk"]:
            at_risk_interns.append(stats)

    # Sort at-risk by streak descending (most consecutive misses first)
    at_risk_interns.sort(key=lambda row: row["current_miss_streak"], reverse=True)

    logger.info(
        "[Standup] Streaks ready actor=%s role=%s range=%s..%s intern_count=%d at_risk=%d threshold=%d source=%s",
        actor.corpus_username or actor.id,
        actor.role,
        date_keys[0] if date_keys else "",
        date_keys[-1] if date_keys else "",
        len(streak_rows),
        len(at_risk_interns),
        STANDUP_MISS_STREAK_THRESHOLD,
        snapshot_meta["snapshot_source"],
    )

    return {
        "range_start": date_keys[0] if date_keys else "",
        "range_end": date_keys[-1] if date_keys else "",
        "batch_id": selected_batch_id,
        "batch_name": batch.name if batch else "",
        "threshold": STANDUP_MISS_STREAK_THRESHOLD,
        "interns": streak_rows,
        "at_risk_interns": at_risk_interns,
        "at_risk_count": len(at_risk_interns),
        "partial": partial,
        "warnings": warnings,
        "snapshot_source": snapshot_meta["snapshot_source"],
    }
