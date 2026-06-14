from __future__ import annotations

import asyncio
from typing import Any

from internship_activity_tracker.infrastructure.gitlab import (
    batch as batch_engine,
)
from internship_activity_tracker.infrastructure.gitlab import (
    groups,
    issues,
    merge_requests,
    projects,
    users,
)
from internship_activity_tracker.infrastructure.gitlab.bridge import run_on_loop
from internship_activity_tracker.services.profile import service as profile_service


def _build_snapshot_key(
    username: str, since: str | None = None, until: str | None = None, project_ids: list[int] | None = None
) -> dict[str, Any]:
    return {
        "username": username.strip().lower(),
        "since": since,
        "until": until,
        "project_ids": tuple(project_ids or ()),
    }


def _snapshot_matches(
    snapshot: dict[str, Any],
    username: str,
    since: str | None = None,
    until: str | None = None,
    project_ids: list[int] | None = None,
) -> bool:
    expected = _build_snapshot_key(username, since=since, until=until, project_ids=project_ids)
    return all(snapshot.get(key) == value for key, value in expected.items())


def _store_compliance_snapshot(
    browser_session,
    username: str,
    user_obj: dict[str, Any],
    projs: dict[str, Any],
    since: str | None = None,
    until: str | None = None,
    project_ids: list[int] | None = None,
) -> None:
    if browser_session is None:
        return
    snapshot = {
        **_build_snapshot_key(username, since=since, until=until, project_ids=project_ids),
        "user_obj": user_obj,
        "projects": projs,
    }
    with browser_session.compliance_snapshot_lock:
        browser_session.compliance_snapshot = snapshot


def _get_compliance_snapshot(
    browser_session,
    username: str,
    since: str | None = None,
    until: str | None = None,
    project_ids: list[int] | None = None,
) -> dict[str, Any] | None:
    if browser_session is None:
        return None
    with browser_session.compliance_snapshot_lock:
        snapshot = dict(browser_session.compliance_snapshot)
    if not snapshot or not _snapshot_matches(snapshot, username, since=since, until=until, project_ids=project_ids):
        return None
    return snapshot


async def _get_gitlab_profile_async(client, username: str, browser_session=None) -> dict:
    username = username.strip()
    result: dict[str, Any] = {"username": username, "status": "Success", "error": None, "data": {}}
    if not username:
        return {"username": username, "status": "Error", "error": "Username is required.", "data": {}}

    try:
        user_obj = await users.get_user_by_username_async(client, username)
        if not user_obj:
            return {"username": username, "status": "Not Found", "error": "User not found", "data": {}}

        user_id = user_obj.get("id")
        if not user_id:
            return {
                "username": username,
                "status": "Error",
                "error": f"Could not resolve GitLab user ID for '{username}'. Check that the OIDC token has sufficient scopes.",
                "data": {},
            }

        projs, user_groups, (user_mrs, mr_stats), (user_issues, issue_stats) = await asyncio.gather(
            projects.get_user_projects_async(client, user_id, username),
            groups.get_user_groups_async(client, user_id, username=username),
            merge_requests.get_user_mrs_async(client, user_id, username=username),
            issues.get_user_issues_async(client, user_id, username=username),
        )

        result["data"] = {
            "user": user_obj,
            "projects": projs,
            "groups": user_groups,
            "mrs": user_mrs,
            "mr_stats": mr_stats,
            "issues": user_issues,
            "issue_stats": issue_stats,
        }
        _store_compliance_snapshot(browser_session, username, user_obj, projs)
    except Exception as exc:
        result["status"] = "Error"
        result["error"] = str(exc)

    return result


def get_gitlab_profile(client, username: str, browser_session=None) -> dict:
    profile = run_on_loop(_get_gitlab_profile_async(client, username, browser_session=browser_session), timeout=120)
    profile.setdefault("data", {})
    return profile


def get_profile_readme(client, username: str) -> dict:
    return profile_service.check_profile_readme(client, username.strip())


def get_user_commits(
    client,
    username: str,
    since: str | None = None,
    until: str | None = None,
    project_ids: list[int] | None = None,
    browser_session=None,
) -> dict:
    snapshot = _get_compliance_snapshot(browser_session, username, since=since, until=until, project_ids=project_ids)
    return batch_engine.fetch_user_commits_only(
        client,
        username,
        since=since,
        until=until,
        project_ids=project_ids,
        cached_user_obj=snapshot.get("user_obj") if snapshot else None,
        cached_projects=snapshot.get("projects") if snapshot else None,
    )


def _build_commits_payload_from_profile(profile_result: dict, username: str) -> dict:
    data = profile_result.get("data") or {}
    return {
        "username": profile_result.get("username") or username,
        "status": profile_result.get("status") or "Error",
        "error": profile_result.get("error"),
        "commits": data.get("commits") or [],
        "commit_stats": data.get("commit_stats") or {},
    }


def get_user_detail(
    client, username: str, since: str | None = None, until: str | None = None, project_ids: list[int] | None = None
) -> dict:
    profile = batch_engine.process_single_user(
        client,
        username,
        since=since,
        until=until,
        project_ids=project_ids,
    )
    if not profile:
        profile = {"username": username, "status": "Error", "error": "User not found", "data": {}}

    profile_data = profile.setdefault("data", {})
    if profile.get("status") == "Success":
        readme_username = str((profile_data.get("user") or {}).get("username") or username).strip()
        profile_data["profile_readme"] = profile_service.check_profile_readme(client, readme_username)

    return {
        "profile": profile,
        "commits": _build_commits_payload_from_profile(profile, username),
    }
