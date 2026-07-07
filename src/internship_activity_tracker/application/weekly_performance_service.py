from __future__ import annotations

from concurrent.futures import ThreadPoolExecutor
from datetime import date, timedelta, timezone

import dateutil.parser
from fastapi import HTTPException, status

# pyrefly: ignore [missing-import]
from app.schemas.weekly_performance import (
    CorpusDailyData,
    DailyData,
    EHRSDailyData,
    GitLabDailyData,
    WeeklyActivityResponse,
)
from internship_activity_tracker.application import user_service
from internship_activity_tracker.infrastructure.corpus.client import CorpusClient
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


def _apply_ehrs_hours(day: DailyData, camp: dict) -> None:
    """Update gitlab active_hours and events_by_hour for an EHRS camp entry."""
    for time_key, label in [("login_time", "Login"), ("logout_time", "Logout")]:
        timestamp = camp.get(time_key)
        if not timestamp:
            continue
        hour = _corpus_ist_hour(timestamp)
        if hour is None:
            continue
        if hour not in day.gitlab.active_hours:
            day.gitlab.active_hours.append(hour)
            day.gitlab.active_hours.sort()
        hour_key = str(hour)
        ev_list = day.gitlab.events_by_hour.setdefault(hour_key, [])
        camp_name = camp.get("camp_name") or "Medical Camp"
        role = camp.get("role") or "Volunteer"
        ev_list.append(
            {
                "type": "ehrs",
                "title": f"[EHRS Camp] {camp_name} ({label}) - {role}",
                "url": "",
                "timestamp": timestamp,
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
        ehrs = day.get("ehrs", {}) if isinstance(day, dict) else day.get("ehrs", {"camps": []})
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
                "camps": ehrs.get("camps", []) if isinstance(ehrs, dict) else ehrs.get("camps", []),
            },
        }

    return WeeklyActivityResponse(
        intern_name=activity.intern_name,
        gitlab_username=activity.gitlab_username,
        corpus_uid=activity.corpus_uid,
        daily_data=daily,  # type: ignore[arg-type]
        total_weekly_time=activity.total_weekly_time,
        audio_fetched=activity.audio_fetched,
        ehrs_fetched=getattr(activity, "ehrs_fetched", False),
        ehrs_badges=getattr(activity, "ehrs_badges", []),
        commits=list(activity.raw_commits) if include_commits else [],
    )


def get_single_weekly_activity(
    current_user,
    client,
    corpus_token: str | None,
    ehrs_token: str | None = None,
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
                            ehrs=EHRSDailyData(camps=[]),
                        )
                    response.daily_data[date_str].corpus.audio_urls.append(entry)
                    _apply_corpus_hour(response.daily_data[date_str], entry)
            response.audio_fetched = True
        except Exception:
            pass

    if ehrs_token:
        try:
            from internship_activity_tracker.application.ehrs_service import get_volunteer_participation
            from internship_activity_tracker.infrastructure.ehrs.client import EHRSClient

            ehrs_client = EHRSClient()
            ehrs_client.token = ehrs_token
            participation = get_volunteer_participation(ehrs_client)

            # pyrefly: ignore [missing-import]
            from app.schemas.ehrs import CampParticipation, VolunteerBadge

            response.ehrs_badges = [VolunteerBadge(**b) for b in participation.get("badges", []) if isinstance(b, dict)]
            for camp in participation.get("camps", []):
                camp_date = camp.get("camp_date")
                if not camp_date:
                    continue
                if not (start.isoformat() <= camp_date <= end.isoformat()):
                    continue
                if camp_date not in response.daily_data:
                    response.daily_data[camp_date] = DailyData(
                        gitlab=GitLabDailyData(),
                        corpus=CorpusDailyData(audio_urls=[]),
                        ehrs=EHRSDailyData(camps=[]),
                    )
                if isinstance(camp, dict):
                    response.daily_data[camp_date].ehrs.camps.append(CampParticipation(**camp))
                _apply_ehrs_hours(response.daily_data[camp_date], camp)
            response.ehrs_fetched = True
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
    ehrs_token: str | None = None,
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
                            ehrs=EHRSDailyData(camps=[]),
                        )
                    response.daily_data[date_str].corpus.audio_urls.append(entry)
                    _apply_corpus_hour(response.daily_data[date_str], entry)
            if all_media:
                response.audio_fetched = True

    if ehrs_token:
        try:
            from internship_activity_tracker.application.ehrs_service import get_volunteer_participation
            from internship_activity_tracker.infrastructure.ehrs.client import EHRSClient

            ehrs_client = EHRSClient()
            ehrs_client.token = ehrs_token
            participation = get_volunteer_participation(ehrs_client)

            for response in responses:
                is_match = False
                if actor:
                    if actor.gitlab_username and response.gitlab_username == actor.gitlab_username:
                        is_match = True
                    elif actor.corpus_username and response.corpus_uid == actor.corpus_username:
                        is_match = True

                if is_match:
                    # pyrefly: ignore [missing-import]
                    from app.schemas.ehrs import CampParticipation, VolunteerBadge

                    response.ehrs_badges = [
                        VolunteerBadge(**b) for b in participation.get("badges", []) if isinstance(b, dict)
                    ]
                    for camp in participation.get("camps", []):
                        camp_date = camp.get("camp_date")
                        if not camp_date:
                            continue
                        if not (start.isoformat() <= camp_date <= end.isoformat()):
                            continue
                        if camp_date not in response.daily_data:
                            response.daily_data[camp_date] = DailyData(
                                gitlab=GitLabDailyData(),
                                corpus=CorpusDailyData(audio_urls=[]),
                                ehrs=EHRSDailyData(camps=[]),
                            )
                        if isinstance(camp, dict):
                            response.daily_data[camp_date].ehrs.camps.append(CampParticipation(**camp))
                        _apply_ehrs_hours(response.daily_data[camp_date], camp)
                    response.ehrs_fetched = True
        except Exception:
            pass

    return responses
