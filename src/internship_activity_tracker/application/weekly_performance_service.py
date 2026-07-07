from __future__ import annotations

from concurrent.futures import ThreadPoolExecutor
from datetime import date, timedelta, timezone

import dateutil.parser
from fastapi import HTTPException, status

# pyrefly: ignore [missing-import]
from app.schemas.weekly_performance import (
    CorpusDailyData,
    DailyData,
    EhrsDailyData,
    GitLabDailyData,
    WeeklyActivityResponse,
)
from internship_activity_tracker.application import user_service
from internship_activity_tracker.infrastructure.corpus.client import CorpusClient
from internship_activity_tracker.infrastructure.ehrs.client import EhrsClient
from internship_activity_tracker.services.weekly_performance.aggregator import (
    aggregate_batch_interns,
    aggregate_intern_data,
)

_IST = timezone(timedelta(hours=5, minutes=30))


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


def _ehrs_ist_hour(entry: dict) -> int | None:
    for key in ("login_time", "logout_time"):
        hour = _corpus_ist_hour(entry.get(key, ""))
        if hour is not None:
            return hour
    return None


def _apply_ehrs_visit(day: DailyData, entry: dict) -> None:
    hour = _ehrs_ist_hour(entry)
    if hour is not None:
        if hour not in day.gitlab.active_hours:
            day.gitlab.active_hours.append(hour)
            day.gitlab.active_hours.sort()
        hour_key = str(hour)
        ev_list = day.gitlab.events_by_hour.setdefault(hour_key, [])
        location = entry.get("location") or "Medical camp"
        ev_list.append(
            {
                "type": "ehrs_volunteer",
                "title": f"[Volunteer] {location}",
                "url": "",
                "timestamp": entry.get("login_time") or entry.get("logout_time") or entry.get("camp_date"),
                "signup": entry.get("signup", False),
                "attendance": entry.get("attendance", False),
                "camp_id": entry.get("camp_id"),
            }
        )


def _identity_email(primary_email: str | None, global_email: str | None) -> str:
    return (primary_email or "").strip() or (global_email or "").strip()


def _fetch_ehrs_activity(email: str, start_iso: str, end_iso: str) -> dict:
    try:
        return EhrsClient().fetch_volunteer_activity(email, start_date=start_iso, end_date=end_iso)
    except Exception:
        return {"email": email, "user": None, "visits": [], "badges": [], "identity_warning": "ehrs_fetch_failed"}


def _apply_ehrs_activity(response: WeeklyActivityResponse, activity: dict) -> None:
    visits = activity.get("visits") if isinstance(activity, dict) else []
    badges = activity.get("badges") if isinstance(activity, dict) else []
    if not isinstance(visits, list):
        visits = []
    if not isinstance(badges, list):
        badges = []

    response.ehrs_identity_warning = activity.get("identity_warning") if isinstance(activity, dict) else None
    response.ehrs_fetched = response.ehrs_identity_warning != "ehrs_fetch_failed"

    for visit in visits:
        if not isinstance(visit, dict):
            continue
        date_str = (visit.get("camp_date") or visit.get("login_time") or "")[:10]
        if not date_str:
            continue
        if date_str not in response.daily_data:
            response.daily_data[date_str] = DailyData(
                gitlab=GitLabDailyData(),
                corpus=CorpusDailyData(audio_urls=[]),
                ehrs=EhrsDailyData(),
            )
        response.daily_data[date_str].ehrs.volunteer_sessions.append(visit)
        if visit.get("attendance"):
            _apply_ehrs_visit(response.daily_data[date_str], visit)

    for badge in badges:
        if not isinstance(badge, dict):
            continue
        date_str = (badge.get("earned_at") or "")[:10]
        if not date_str:
            continue
        if date_str not in response.daily_data:
            response.daily_data[date_str] = DailyData(
                gitlab=GitLabDailyData(),
                corpus=CorpusDailyData(audio_urls=[]),
                ehrs=EhrsDailyData(),
            )
        response.daily_data[date_str].ehrs.badges.append(badge)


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
            "ehrs": {
                "volunteer_sessions": (day.get("ehrs", {}) if isinstance(day, dict) else {}).get(
                    "volunteer_sessions", []
                ),
                "badges": (day.get("ehrs", {}) if isinstance(day, dict) else {}).get("badges", []),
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
                            ehrs=EhrsDailyData(),
                        )
                    response.daily_data[date_str].corpus.audio_urls.append(entry)
                    _apply_corpus_hour(response.daily_data[date_str], entry)
            response.audio_fetched = True
        except Exception:
            pass

    ehrs_email = _identity_email(current_user.email, current_user.global_email)
    if ehrs_email:
        _apply_ehrs_activity(
            response,
            _fetch_ehrs_activity(ehrs_email, start.isoformat(), end.isoformat()),
        )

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


def _fetch_ehrs_for_email(email: str, start_iso: str, end_iso: str) -> dict:
    return _fetch_ehrs_activity(email, start_iso, end_iso) if email else {}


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
        primary_email = getattr(intern, "email", None) or ""
        db_user = None
        if not (global_email and global_username and corpus_username):
            db_user = user_service.get_user_by_username(session, intern.gitlab_username)
            if db_user:
                if not global_email:
                    global_email = (db_user.get("global_email") or "").strip() or None
                if not global_username:
                    global_username = (db_user.get("global_username") or "").strip() or None
                if not corpus_username:
                    corpus_username = (db_user.get("corpus_username") or "").strip()
                if not primary_email:
                    primary_email = (db_user.get("email") or "").strip()
        intern_rows.append(
            {
                "gitlab_username": intern.gitlab_username,
                "corpus_username": corpus_username,
                "name": intern.name or intern.gitlab_username,
                "global_username": global_username,
                "global_email": global_email,
                "email": primary_email,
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
                            ehrs=EhrsDailyData(),
                        )
                    response.daily_data[date_str].corpus.audio_urls.append(entry)
                    _apply_corpus_hour(response.daily_data[date_str], entry)
            if all_media:
                response.audio_fetched = True

    ehrs_email_map = {
        str(row.get("gitlab_username") or ""): _identity_email(
            str(row.get("email") or ""),
            str(row.get("global_email") or ""),
        )
        for row in intern_rows
    }
    ehrs_emails = [ehrs_email_map.get(response.gitlab_username, "") for response in responses]
    ehrs_workers = min(sum(1 for email in ehrs_emails if email), 8)
    if ehrs_workers:
        start_iso = start.isoformat()
        end_iso = end.isoformat()
        with ThreadPoolExecutor(max_workers=ehrs_workers) as pool:
            ehrs_list = list(pool.map(lambda email: _fetch_ehrs_for_email(email, start_iso, end_iso), ehrs_emails))
        for response, ehrs_activity in zip(responses, ehrs_list, strict=False):
            if ehrs_activity:
                _apply_ehrs_activity(response, ehrs_activity)

    return responses
