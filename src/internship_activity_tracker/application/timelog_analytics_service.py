from __future__ import annotations

import logging
from concurrent.futures import ThreadPoolExecutor
from datetime import date as _date
from datetime import timedelta
from typing import Any

from internship_activity_tracker.application import compliance_service

logger = logging.getLogger(__name__)


def _date_range(since: str, until: str) -> list[str]:
    start = _date.fromisoformat(since[:10])
    end = _date.fromisoformat(until[:10])
    if end < start:
        start, end = end, start
    return [(start + timedelta(days=i)).isoformat() for i in range((end - start).days + 1)]


def _project_name_lookup(profile_data: dict[str, Any]) -> dict[int, str]:
    projects = (profile_data.get("projects") or {}).get("all") or []
    return {
        p["id"]: p.get("name_with_namespace") or p.get("name") or str(p["id"])
        for p in projects
        if p.get("id") is not None
    }


def _project_breakdown(
    user_mrs: list[dict[str, Any]], user_issues: list[dict[str, Any]], project_names: dict[int, str]
) -> list[dict[str, Any]]:
    totals: dict[int, int] = {}
    for item in list(user_mrs) + list(user_issues):
        pid = item.get("project_id")
        if pid is None:
            continue
        seconds = (item.get("time_stats") or {}).get("total_time_spent") or 0
        if seconds:
            totals[pid] = totals.get(pid, 0) + int(seconds)

    breakdown = [
        {"project_id": pid, "project_path": project_names.get(pid, str(pid)), "hours": round(seconds / 3600, 2)}
        for pid, seconds in totals.items()
    ]
    breakdown.sort(key=lambda row: row["hours"], reverse=True)
    return breakdown


def _empty_intern_result(username: str, name: str, since: str, until: str) -> dict[str, Any]:
    return {
        "gitlab_username": username,
        "name": name or username,
        "since": since,
        "until": until,
        "total_hours": 0.0,
        "expected_hours_target": None,
        "below_target": False,
        "daily_breakdown": [{"date": d, "hours": 0.0} for d in _date_range(since, until)],
        "category_breakdown": {"issues": 0.0, "mrs": 0.0},
        "project_breakdown": [],
    }


def get_intern_timelog_analytics(
    client,
    username: str,
    *,
    since: str,
    until: str,
    name: str = "",
    expected_weekly_hours: float | None = None,
    browser_session=None,
) -> dict[str, Any]:
    """Per-intern time-log analytics: daily/category/project breakdown plus target comparison.

    Fetches data via the existing `compliance_service.get_user_detail` pipeline
    (which itself uses `timelogs.py`'s multi-strategy fetch) — no duplicate fetching logic.
    """
    detail = compliance_service.get_user_detail(
        client, username, since=since, until=until, browser_session=browser_session
    )
    profile = detail.get("profile") or {}
    profile_data = profile.get("data") or {}

    daily_time_spent: dict[str, int] = profile_data.get("daily_time_spent") or {}
    daily_categorized: dict[str, dict[str, int]] = profile_data.get("daily_time_categorized") or {}
    total_seconds = int(profile_data.get("total_time_spent_seconds") or 0)

    all_dates = _date_range(since, until)
    daily_breakdown = [{"date": d, "hours": round(daily_time_spent.get(d, 0) / 3600, 2)} for d in all_dates]

    issues_seconds = 0
    mrs_seconds = 0
    for day_cats in daily_categorized.values():
        issues_seconds += (day_cats.get("issues_open") or 0) + (day_cats.get("issues_closed") or 0)
        mrs_seconds += (day_cats.get("mrs_open") or 0) + (day_cats.get("mrs_merged") or 0)

    project_names = _project_name_lookup(profile_data)
    project_breakdown = _project_breakdown(
        profile_data.get("mrs") or [], profile_data.get("issues") or [], project_names
    )

    total_hours = round(total_seconds / 3600, 2)
    expected_target: float | None = None
    below_target = False
    if expected_weekly_hours is not None:
        expected_target = round(expected_weekly_hours * len(all_dates) / 7, 2)
        below_target = total_hours < expected_target

    return {
        "gitlab_username": username,
        "name": name or username,
        "since": since,
        "until": until,
        "total_hours": total_hours,
        "expected_hours_target": expected_target,
        "below_target": below_target,
        "daily_breakdown": daily_breakdown,
        "category_breakdown": {"issues": round(issues_seconds / 3600, 2), "mrs": round(mrs_seconds / 3600, 2)},
        "project_breakdown": project_breakdown,
    }


def get_batch_timelog_analytics(
    client,
    interns: list,
    *,
    since: str,
    until: str,
    expected_weekly_hours: float | None = None,
    allowed_usernames: list[str] | None = None,
) -> dict[str, Any]:
    """Batch time-log analytics — runs per-intern analytics concurrently."""
    allowed = set(allowed_usernames) if allowed_usernames is not None else None
    filtered = [intern for intern in interns if allowed is None or intern.gitlab_username in allowed]

    result_by_username: dict[str, dict[str, Any]] = {}
    if filtered:
        workers = min(len(filtered), 8)
        with ThreadPoolExecutor(max_workers=workers) as pool:
            futures = {
                pool.submit(
                    get_intern_timelog_analytics,
                    client,
                    intern.gitlab_username,
                    since=since,
                    until=until,
                    name=intern.name or intern.gitlab_username,
                    expected_weekly_hours=expected_weekly_hours,
                ): intern
                for intern in filtered
            }
            for future, intern in futures.items():
                try:
                    result_by_username[intern.gitlab_username] = future.result()
                except Exception:
                    logger.warning("[TimelogAnalytics/%s] fetch failed", intern.gitlab_username, exc_info=True)
                    result_by_username[intern.gitlab_username] = _empty_intern_result(
                        intern.gitlab_username, intern.name or intern.gitlab_username, since, until
                    )

    results = [result_by_username[intern.gitlab_username] for intern in filtered]

    total_hours = sum(r["total_hours"] for r in results)
    average_hours = round(total_hours / len(results), 2) if results else 0.0
    below_target_count = sum(1 for r in results if r.get("below_target"))

    return {
        "interns": results,
        "batch_summary": {
            "total_hours": round(total_hours, 2),
            "average_hours": average_hours,
            "expected_hours_target": expected_weekly_hours,
            "below_target_count": below_target_count,
        },
    }
