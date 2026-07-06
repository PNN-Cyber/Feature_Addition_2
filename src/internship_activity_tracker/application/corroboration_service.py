"""Cross-signal corroboration checks — validate self-reported data against
objective GitLab/Corpus activity and surface discrepancies as dismissible
flags for mentor review (see issue #87 for the overall design).

This module currently implements one check type:

  unfiled_blocker — a keyword/phrase describing an obstacle recurs across a
      user's standup submissions over a rolling window without a matching
      GitLab issue ever being filed for it.

Sibling check types (missing standups vs. GitLab activity, GitLab activity
with no standup, worklog/GitLab conflicts, presence with zero activity) are
tracked under #88–#90 and #92 and are out of scope here.
"""

from __future__ import annotations

import logging
import os
import re
from datetime import date, datetime, timedelta, timezone
from typing import Any

from sqlalchemy import select
from sqlalchemy.orm import Session, selectinload

from internship_activity_tracker.application.access import can_access_batch
from internship_activity_tracker.application.exceptions import ConflictError, ForbiddenError, NotFoundError
from internship_activity_tracker.application.serializers import corroboration_flag_to_dict
from internship_activity_tracker.application.standup_service import fetch_user_standup_entries
from internship_activity_tracker.infrastructure.gitlab import issues as gitlab_issues
from internship_activity_tracker.infrastructure.gitlab import users as gitlab_users
from internship_activity_tracker.infrastructure.gitlab.bridge import run_on_loop
from internship_activity_tracker.infrastructure.models import CorroborationFlag, User

logger = logging.getLogger(__name__)

CHECK_TYPE_UNFILED_BLOCKER = "unfiled_blocker"
VALID_CHECK_TYPES = {CHECK_TYPE_UNFILED_BLOCKER}

# Relevant rubric parameters per #91: shows_initiative, accepts_responsibility,
# communicates_well. A recurring, never-filed blocker most directly reflects a
# lack of initiative, so that is the single `related_parameter_key` recorded.
UNFILED_BLOCKER_PARAMETER_KEY = "shows_initiative"

DEFAULT_BLOCKER_WINDOW_DAYS = max(1, int(os.getenv("UNFILED_BLOCKER_WINDOW_DAYS", "14")))
DEFAULT_BLOCKER_MIN_OCCURRENCES = max(2, int(os.getenv("UNFILED_BLOCKER_MIN_OCCURRENCES", "3")))
GITLAB_ISSUE_LOOKUP_TIMEOUT_SECONDS = max(
    1.0, float(os.getenv("UNFILED_BLOCKER_ISSUE_LOOKUP_TIMEOUT_SECONDS", "30"))
)

# ── Pure text-matching helpers (no I/O — unit-testable in isolation) ──────────

_STOPWORDS = {
    "a",
    "an",
    "the",
    "to",
    "for",
    "on",
    "of",
    "and",
    "with",
    "from",
    "at",
    "in",
    "is",
    "was",
    "were",
    "be",
    "been",
    "my",
    "our",
    "their",
    "his",
    "her",
    "it",
    "this",
    "that",
    "still",
    "again",
    "today",
    "yet",
}

# Precision-first: only phrases that follow an explicit blocker-indicator cue
# are treated as candidate obstacles. Bounded quantifiers keep this cheap.
_BLOCKER_PATTERNS = [
    re.compile(r"\bblocked\s+(?:on|by|due to|because of)\s+([a-z0-9][\w \-/]{2,80})", re.IGNORECASE),
    re.compile(r"\bblocker[:\-]?\s+([a-z0-9][\w \-/]{2,80})", re.IGNORECASE),
    re.compile(r"\bstuck\s+(?:on|with|at)\s+([a-z0-9][\w \-/]{2,80})", re.IGNORECASE),
    re.compile(r"\bwaiting\s+(?:on|for)\s+([a-z0-9][\w \-/]{2,80})", re.IGNORECASE),
    re.compile(r"\bunable\s+to\s+([a-z0-9][\w \-/]{2,80})", re.IGNORECASE),
    re.compile(r"\bno\s+access\s+to\s+([a-z0-9][\w \-/]{2,80})", re.IGNORECASE),
    re.compile(
        r"\bpending\s+(?:approval|access|response)\s+(?:for|on|from)\s+([a-z0-9][\w \-/]{2,80})",
        re.IGNORECASE,
    ),
]

_SIGNATURE_MAX_WORDS = 6
_TOKEN_PATTERN = re.compile(r"[a-z0-9]+")


def _normalize_phrase(raw: str) -> tuple[str, str]:
    """Return (signature, display_text) for a raw matched obstacle phrase."""
    cleaned = re.split(r"[.,;\n]", raw.strip(), maxsplit=1)[0].strip()
    tokens = [t for t in _TOKEN_PATTERN.findall(cleaned.lower()) if t not in _STOPWORDS]
    tokens = tokens[:_SIGNATURE_MAX_WORDS]
    return " ".join(tokens), cleaned


def extract_blocker_mentions(text: str) -> list[tuple[str, str]]:
    """Return (signature, display_text) pairs for each distinct obstacle mentioned in text."""
    mentions: list[tuple[str, str]] = []
    seen_signatures: set[str] = set()
    for pattern in _BLOCKER_PATTERNS:
        for match in pattern.finditer(text):
            signature, display = _normalize_phrase(match.group(1))
            if not signature or signature in seen_signatures:
                continue
            seen_signatures.add(signature)
            mentions.append((signature, display))
    return mentions


def _parse_entry_date(entry: dict[str, Any]) -> date | None:
    uploaded_at = entry.get("uploaded_at")
    if not uploaded_at:
        return None
    try:
        return datetime.fromisoformat(str(uploaded_at).replace("Z", "+00:00")).date()
    except ValueError:
        return None


def _collect_blocker_mentions(
    standup_entries: list[dict[str, Any]], window_start: date, as_of: date
) -> dict[str, dict[str, Any]]:
    groups: dict[str, dict[str, Any]] = {}
    for entry in standup_entries:
        entry_date = _parse_entry_date(entry)
        if entry_date is None or not (window_start <= entry_date <= as_of):
            continue
        text = " ".join(filter(None, [str(entry.get("title") or ""), str(entry.get("description") or "")]))
        if not text.strip():
            continue
        for signature, display_text in extract_blocker_mentions(text):
            group = groups.setdefault(signature, {"display_text": display_text, "dates": set()})
            group["dates"].add(entry_date)
    return groups


def _issue_text_tokens(issue: dict[str, Any]) -> set[str]:
    text = " ".join(filter(None, [str(issue.get("title") or ""), str(issue.get("description") or "")]))
    return {t for t in _TOKEN_PATTERN.findall(text.lower()) if t not in _STOPWORDS}


def _has_matching_issue(signature: str, issues: list[dict[str, Any]], *, min_overlap: int = 2) -> bool:
    phrase_tokens = set(signature.split())
    if not phrase_tokens:
        return False
    required_overlap = min(min_overlap, len(phrase_tokens))
    for issue in issues:
        overlap = phrase_tokens & _issue_text_tokens(issue)
        if len(overlap) >= required_overlap:
            return True
    return False


def find_unfiled_blockers(
    standup_entries: list[dict[str, Any]],
    issues: list[dict[str, Any]],
    *,
    as_of: date,
    window_days: int = DEFAULT_BLOCKER_WINDOW_DAYS,
    min_occurrences: int = DEFAULT_BLOCKER_MIN_OCCURRENCES,
) -> list[dict[str, Any]]:
    """Find obstacle phrases that recur across standups without a matching filed issue.

    Pure function — takes already-fetched standup entries (normalized Corpus
    audio dicts with ``title``/``description``/``uploaded_at``) and GitLab
    issues (dicts with ``title``/``description``), and returns flag dicts
    ready for persistence: ``{"flagged_date": date, "description": str}``.
    """
    window_start = as_of - timedelta(days=window_days)
    groups = _collect_blocker_mentions(standup_entries, window_start, as_of)

    flags: list[dict[str, Any]] = []
    for signature, group in groups.items():
        dates = sorted(group["dates"])
        if len(dates) < min_occurrences:
            continue
        if _has_matching_issue(signature, issues):
            continue
        first_date, last_date = dates[0], dates[-1]
        flags.append(
            {
                "flagged_date": last_date,
                "description": (
                    f'Recurring blocker "{group["display_text"]}" mentioned in standups on '
                    f"{len(dates)} separate days between {first_date.isoformat()} and "
                    f"{last_date.isoformat()}, with no matching GitLab issue filed."
                ),
            }
        )
    flags.sort(key=lambda f: f["flagged_date"], reverse=True)
    return flags


# ── Access control ────────────────────────────────────────────────────────────


def _can_access_target(session: Session, actor: User, target: User) -> bool:
    if actor.id == target.id:
        return True
    if actor.role == "admin":
        return True
    if actor.role == "mentor" and target.batch_id is not None:
        return can_access_batch(session, actor, target.batch_id)
    return False


# ── GitLab issue lookup (I/O) ─────────────────────────────────────────────────


async def _fetch_user_issues_for_check(
    client: Any, gitlab_username: str, since: str, until: str
) -> list[dict[str, Any]]:
    user_obj = await gitlab_users.get_user_by_username_async(client, gitlab_username)
    if not user_obj or not user_obj.get("id"):
        return []
    issues_list, _stats = await gitlab_issues.get_user_issues_async(
        client, user_obj["id"], username=gitlab_username, since=since, until=until
    )
    return issues_list


def _fetch_filed_issues(gitlab_client: Any, gitlab_username: str | None, window_start: date, as_of: date) -> list[dict]:
    if not gitlab_username or gitlab_client is None:
        return []
    try:
        return run_on_loop(
            _fetch_user_issues_for_check(
                gitlab_client, gitlab_username, window_start.isoformat(), as_of.isoformat()
            ),
            timeout=GITLAB_ISSUE_LOOKUP_TIMEOUT_SECONDS,
        )
    except Exception:
        logger.warning("[Corroboration] Issue lookup failed for gitlab_username=%s", gitlab_username, exc_info=True)
        return []


# ── Persistence ────────────────────────────────────────────────────────────────


def _persist_flags(session: Session, target: User, flags: list[dict[str, Any]]) -> list[CorroborationFlag]:
    rows: list[CorroborationFlag] = []
    for flag in flags:
        existing = session.scalar(
            select(CorroborationFlag).where(
                CorroborationFlag.user_id == target.id,
                CorroborationFlag.check_type == CHECK_TYPE_UNFILED_BLOCKER,
                CorroborationFlag.description == flag["description"],
                CorroborationFlag.resolved.is_(False),
            )
        )
        if existing is not None:
            rows.append(existing)
            continue
        row = CorroborationFlag(
            user_id=target.id,
            check_type=CHECK_TYPE_UNFILED_BLOCKER,
            flagged_date=flag["flagged_date"],
            related_parameter_key=UNFILED_BLOCKER_PARAMETER_KEY,
            description=flag["description"],
            resolved=False,
            created_at=datetime.now(timezone.utc),
        )
        session.add(row)
        session.flush()
        rows.append(row)
    return rows


# ── Public entry points ────────────────────────────────────────────────────────


def run_unfiled_blocker_check(
    session: Session,
    actor: User,
    target: User,
    corpus_token: str,
    gitlab_client: Any = None,
    *,
    as_of: date | None = None,
) -> list[dict[str, Any]]:
    """Run the unfiled-blocker check for a single user and persist any new flags."""
    if not _can_access_target(session, actor, target):
        raise ForbiddenError("You do not have access to this user's corroboration flags.")
    if not target.corpus_username:
        raise ConflictError("User has no corpus_username configured.")

    resolved_as_of = as_of or datetime.now(timezone.utc).date()
    window_start = resolved_as_of - timedelta(days=DEFAULT_BLOCKER_WINDOW_DAYS)

    standup_entries = fetch_user_standup_entries(corpus_token, target.corpus_username)
    filed_issues = _fetch_filed_issues(gitlab_client, target.gitlab_username, window_start, resolved_as_of)

    flags = find_unfiled_blockers(standup_entries, filed_issues, as_of=resolved_as_of)
    rows = _persist_flags(session, target, flags)
    return [corroboration_flag_to_dict(row) for row in rows]


def list_flags(
    session: Session,
    actor: User,
    *,
    user_id: int | None = None,
    check_type: str | None = None,
    resolved: bool | None = None,
) -> list[dict[str, Any]]:
    query = (
        select(CorroborationFlag)
        .options(selectinload(CorroborationFlag.user))
        .order_by(CorroborationFlag.flagged_date.desc(), CorroborationFlag.id.desc())
    )

    if user_id is not None:
        target = session.get(User, user_id)
        if target is None:
            raise NotFoundError(f"User {user_id} not found.")
        if not _can_access_target(session, actor, target):
            raise ForbiddenError("You do not have access to this user's corroboration flags.")
        query = query.where(CorroborationFlag.user_id == user_id)
    elif actor.role == "admin":
        pass
    elif actor.role == "mentor":
        allowed_batch_ids = {assignment.batch_id for assignment in actor.mentor_batches}
        if not allowed_batch_ids:
            return []
        query = query.join(User, CorroborationFlag.user_id == User.id).where(User.batch_id.in_(allowed_batch_ids))
    else:
        query = query.where(CorroborationFlag.user_id == actor.id)

    if check_type is not None:
        query = query.where(CorroborationFlag.check_type == check_type)
    if resolved is not None:
        query = query.where(CorroborationFlag.resolved.is_(resolved))

    flags = session.scalars(query).all()
    return [corroboration_flag_to_dict(flag) for flag in flags]


def dismiss_flag(
    session: Session,
    actor: User,
    flag_id: int,
    resolution_note: str | None = None,
) -> dict[str, Any]:
    if actor.role not in ("mentor", "admin"):
        raise ForbiddenError("Only mentors and admins can dismiss corroboration flags.")

    flag = session.get(CorroborationFlag, flag_id)
    if flag is None:
        raise NotFoundError("Corroboration flag not found.")

    target = session.get(User, flag.user_id)
    if target is None or not _can_access_target(session, actor, target):
        raise ForbiddenError("You do not have access to this corroboration flag.")

    flag.resolved = True
    flag.resolution_note = (resolution_note or "").strip() or None
    session.flush()
    return corroboration_flag_to_dict(flag)
