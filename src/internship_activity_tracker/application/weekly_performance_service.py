from __future__ import annotations

from concurrent.futures import ThreadPoolExecutor
from datetime import date, timedelta, timezone

import dateutil.parser
from fastapi import HTTPException, status

# pyrefly: ignore [missing-import]
from app.schemas.weekly_performance import CorpusDailyData, DailyData, GitLabDailyData, WeeklyActivityResponse
from internship_activity_tracker.application import user_service
from internship_activity_tracker.infrastructure.corpus.client import CorpusClient
from internship_activity_tracker.services.weekly_performance.aggregator import (
    aggregate_batch_interns,
    aggregate_intern_data,
)

_IST = timezone(timedelta(hours=5, minutes=30))

DEFAULT_SUGGESTED_GRADE_WEIGHTS = {
    "punctuality": 0.25,
    "worklog_maintenance": 0.25,
    "faculty_evaluation": 0.20,
    "mentor_evaluation": 0.20,
    "reciprocity_ratio": 0.10,
}


def _corpus_ist_hour(created_at: str) -> int | None:
    """Return IST hour from a corpus created_at timestamp (assumed UTC if no tz info)."""
    if not created_at:
        return None
    try:
        dt = dateutil.parser.isoparse(created_at)
        if dt.tzinfo is None:
            dt = dt.replace(tzinfo=timezone.utc)
        return dt.astimezone(_IST).hour
    except Exception:
        return None


def _clamp_score(value: float | int | None) -> float:
    if value is None:
        return 0.0
    return min(max(float(value), 0.0), 100.0)


def _reciprocity_score(reciprocity_ratio: float | int | None) -> float:
    if reciprocity_ratio is None:
        return 0.0
    ratio = float(reciprocity_ratio)
    if ratio <= 1:
        return _clamp_score(ratio * 100)
    return _clamp_score(ratio)


def compute_suggested_grade(
    *,
    punctuality: float | int | None,
    worklog_maintenance: float | int | None,
    faculty_evaluation: float | int | None,
    mentor_evaluation: float | int | None,
    reciprocity_ratio: float | int | None,
    weights: dict[str, float] | None = None,
) -> dict:
    """Compute the composite grade suggestion from documented weighted inputs.

    Inputs are 0-100 scores except `reciprocity_ratio`, which is read from
    review_reciprocity_stats as a 0-1 ratio and converted to a 0-100 score.
    Product weights are centralized here so they can be changed without
    touching callers; the current implementation assigns reciprocity 10%.
    """
    configured_weights = dict(DEFAULT_SUGGESTED_GRADE_WEIGHTS)
    if weights:
        configured_weights.update(weights)

    total_weight = sum(weight for weight in configured_weights.values() if weight > 0)
    if total_weight <= 0:
        raise ValueError("At least one suggested grade weight must be positive.")

    normalized_weights = {
        name: max(weight, 0.0) / total_weight for name, weight in configured_weights.items()
    }
    components = {
        "punctuality": _clamp_score(punctuality),
        "worklog_maintenance": _clamp_score(worklog_maintenance),
        "faculty_evaluation": _clamp_score(faculty_evaluation),
        "mentor_evaluation": _clamp_score(mentor_evaluation),
        "reciprocity_ratio": _reciprocity_score(reciprocity_ratio),
    }
    score = sum(components[name] * normalized_weights.get(name, 0.0) for name in components)

    return {
        "score": round(score, 2),
        "components": components,
        "weights": normalized_weights,
    }


def _apply_corpus_hour(day: DailyData, entry: dict) -> None:
    """Update gitlab active_hours and events_by_hour for a corpus media entry."""
    hour = _corpus_ist_hour(entry.get("created_at", ""))
    if hour is None:
        return
    if hour not in day.gitlab.active_hours:
        day.gitlab.active_hours.append(hour)
        day.gitlab.active_hours.sort()
    hour_key = str(hour)
    ev_list = day.gitlab.events_by_hour.setdefault(hour_key, [])
    filename = entry.get("filename") or entry.get("url", "").split("/")[-1] or "Corpus upload"
    media_type = entry.get("media_type", "file")
    ev_list.append(
        {
            "type": "corpus",
            "title": f"[{media_type.capitalize()}] {filename}",
            "url": entry.get("url", ""),
            "timestamp": entry.get("created_at", ""),
        }
    )


def parse_date(date_str: str, field_name: str) -> date:
    try:
        return date.fromisoformat(date_str)
    except (ValueError, TypeError):
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail=f"'{field_name}' must be a valid ISO date string (YYYY-MM-DD). Got: '{date_str}'",
        )


def activity_to_response(activity, *, include_commits: bool = False) -> WeeklyActivityResponse:
    daily = {}
    for date_str, day in activity.daily_data.items():
        gitlab = day.get("gitlab", {}) if isinstance(day, dict) else day["gitlab"]
        corpus = day.get("corpus", {}) if isinstance(day, dict) else day["corpus"]
        events = gitlab.get("events_by_hour", {}) if isinstance(gitlab, dict) else {}
        events_str = {str(key): value for key, value in events.items()}
        daily[date_str] = {
            "gitlab": {
                "mrs": gitlab.get("mrs", 0) if isinstance(gitlab, dict) else gitlab["mrs"],
                "issues": gitlab.get("issues", 0) if isinstance(gitlab, dict) else gitlab["issues"],
                "commits": gitlab.get("commits", 0) if isinstance(gitlab, dict) else gitlab["commits"],
                "time_spent_seconds": gitlab.get("time_spent_seconds", 0)
                if isinstance(gitlab, dict)
                else gitlab["time_spent_seconds"],
                "mrs_open_time": gitlab.get("mrs_open_time", 0)
                if isinstance(gitlab, dict)
                else gitlab.get("mrs_open_time", 0),
                "mrs_merged_time": gitlab.get("mrs_merged_time", 0)
                if isinstance(gitlab, dict)
                else gitlab.get("mrs_merged_time", 0),
                "issues_open_time": gitlab.get("issues_open_time", 0)
                if isinstance(gitlab, dict)
                else gitlab.get("issues_open_time", 0),
                "issues_closed_time": gitlab.get("issues_closed_time", 0)
                if isinstance(gitlab, dict)
                else gitlab.get("issues_closed_time", 0),
                "active_hours": gitlab.get("active_hours", []) if isinstance(gitlab, dict) else gitlab["active_hours"],
                "activity_timestamps": gitlab.get("activity_timestamps", []) if isinstance(gitlab, dict) else [],
                "events_by_hour": events_str,
            },
            "corpus": {
                "audio_urls": corpus.get("audio_urls", []) if isinstance(corpus, dict) else corpus["audio_urls"],
            },
        }

    return WeeklyActivityResponse(
        intern_name=activity.intern_name,
        gitlab_username=activity.gitlab_username,
        corpus_uid=activity.corpus_uid,
        daily_data=daily,  # type: ignore[arg-type]
        total_weekly_time=activity.total_weekly_time,
        audio_fetched=activity.audio_fetched,
        commits=list(activity.raw_commits) if include_commits else [],
    )


def get_single_weekly_activity(
    current_user,
    client,
    corpus_token: str | None,
    *,
    start_date: str | None,
    end_date: str | None,
    include_commits: bool = False,
) -> WeeklyActivityResponse:
    today = date.today()
    start = parse_date(start_date, "start_date") if start_date else today - timedelta(days=7)
    end = parse_date(end_date, "end_date") if end_date else today
    if start > end:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY, detail="start_date must be on or before end_date."
        )

    gitlab_username = (current_user.gitlab_username or "").strip()
    if not gitlab_username:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail="Your profile doesn't have a GitLab username set. Please update it via PATCH /api/me before fetching weekly performance.",
        )

    activity = aggregate_intern_data(
        gl_client=client,
        gitlab_username=gitlab_username,
        corpus_uid=current_user.corpus_username,
        intern_name=current_user.name,
        start_date=start,
        end_date=end,
        global_username=current_user.global_username,
        global_email=current_user.global_email,
    )
    response = activity_to_response(activity, include_commits=include_commits)

    if corpus_token and current_user.corpus_username:
        try:
            corpus_client = CorpusClient()
            corpus_client.token = corpus_token
            records = corpus_client.fetch_records(
                current_user.corpus_username,
                start_date=start.isoformat(),
                end_date=end.isoformat(),
            )
            all_media = corpus_client.extract_all_media(records)
            for bucket in all_media.values():
                for entry in bucket:
                    date_str = (entry.get("published_date") or entry.get("created_at", ""))[:10]
                    if not date_str:
                        continue
                    if date_str not in response.daily_data:
                        response.daily_data[date_str] = DailyData(
                            gitlab=GitLabDailyData(),
                            corpus=CorpusDailyData(audio_urls=[]),
                        )
                    response.daily_data[date_str].corpus.audio_urls.append(entry)
                    _apply_corpus_hour(response.daily_data[date_str], entry)
            response.audio_fetched = True
        except Exception:
            pass

    return response


def _fetch_corpus_media(corpus_uid: str, corpus_token: str, start_iso: str, end_iso: str) -> dict:
    """Fetch and extract Corpus media for one user. Safe to call from a thread pool."""
    try:
        client = CorpusClient()
        client.token = corpus_token
        records = client.fetch_records(corpus_uid, start_date=start_iso, end_date=end_iso)
        return client.extract_all_media(records)
    except Exception:
        return {}


def get_batch_weekly_activity(
    session,
    actor,
    client,
    interns: list,
    *,
    start_date: str,
    end_date: str,
    allowed_usernames: list[str] | None,
    corpus_token: str | None = None,
    include_commits: bool = False,
) -> list[WeeklyActivityResponse]:
    start = parse_date(start_date, "start_date")
    end = parse_date(end_date, "end_date")
    if start > end:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY, detail="start_date must be on or before end_date."
        )

    allowed = set(allowed_usernames) if allowed_usernames is not None else None
    filtered_interns = [intern for intern in interns if allowed is None or intern.gitlab_username in allowed]

    intern_rows = []
    for intern in filtered_interns:
        global_email = intern.global_email
        global_username = intern.global_username
        corpus_username = intern.corpus_username or ""
        if not (global_email and global_username and corpus_username):
            user = user_service.get_user_by_username(session, intern.gitlab_username)
            if user:
                if not global_email:
                    global_email = (user.get("global_email") or "").strip() or None
                if not global_username:
                    global_username = (user.get("global_username") or "").strip() or None
                if not corpus_username:
                    corpus_username = (user.get("corpus_username") or "").strip()
        intern_rows.append(
            {
                "gitlab_username": intern.gitlab_username,
                "corpus_username": corpus_username,
                "name": intern.name or intern.gitlab_username,
                "global_username": global_username,
                "global_email": global_email,
            }
        )

    results = aggregate_batch_interns(
        gl_client=client,
        intern_rows=intern_rows,  # type: ignore[arg-type]
        start_date=start,
        end_date=end,
    )
    responses = [activity_to_response(activity, include_commits=include_commits) for activity in results]

    # Augment with corpus data (active_hours + events_by_hour) if a token is available
    if corpus_token:
        corpus_username_map = {row["gitlab_username"]: row["corpus_username"] for row in intern_rows}
        start_iso = start.isoformat()
        end_iso = end.isoformat()
        corpus_uids = [corpus_username_map.get(r.gitlab_username, "") for r in responses]

        def _fetch(uid: str) -> dict:
            return _fetch_corpus_media(uid, corpus_token, start_iso, end_iso) if uid else {}

        workers = min(sum(1 for u in corpus_uids if u), 8)
        if workers:
            with ThreadPoolExecutor(max_workers=workers) as pool:
                media_list = list(pool.map(_fetch, corpus_uids))
        else:
            media_list = [{} for _ in corpus_uids]

        for response, all_media in zip(responses, media_list, strict=False):
            for bucket in all_media.values():
                for entry in bucket:
                    date_str = (entry.get("published_date") or entry.get("created_at", ""))[:10]
                    if not date_str:
                        continue
                    if date_str not in response.daily_data:
                        response.daily_data[date_str] = DailyData(
                            gitlab=GitLabDailyData(),
                            corpus=CorpusDailyData(audio_urls=[]),
                        )
                    response.daily_data[date_str].corpus.audio_urls.append(entry)
                    _apply_corpus_hour(response.daily_data[date_str], entry)
            if all_media:
                response.audio_fetched = True

    return responses
