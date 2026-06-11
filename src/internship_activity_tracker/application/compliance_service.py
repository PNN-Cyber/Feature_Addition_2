from __future__ import annotations

import asyncio

from internship_activity_tracker.infrastructure.gitlab import (
    batch as batch_engine,
    groups,
    issues,
    merge_requests,
    projects,
    users,
)
from internship_activity_tracker.infrastructure.gitlab.bridge import run_on_loop
from internship_activity_tracker.services.profile import service as profile_service


async def _get_gitlab_profile_async(client, username: str) -> dict:
    username = username.strip()
    result = {"username": username, "status": "Success", "error": None, "data": {}}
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
    except Exception as exc:
        result["status"] = "Error"
        result["error"] = str(exc)

    return result


def get_gitlab_profile(client, username: str) -> dict:
    profile = run_on_loop(_get_gitlab_profile_async(client, username), timeout=120)
    profile_data = profile.setdefault("data", {})
    if profile.get("status") == "Success":
        readme_username = str((profile_data.get("user") or {}).get("username") or username).strip()
        profile_data["profile_readme"] = profile_service.check_profile_readme(client, readme_username)
    else:
        profile_data.setdefault("profile_readme", {})
    return profile


def get_user_commits(client, username: str, since: str | None = None, until: str | None = None, project_ids: list[int] | None = None) -> dict:
    return batch_engine.fetch_user_commits_only(
        client,
        username,
        since=since,
        until=until,
        project_ids=project_ids,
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


def get_user_detail(client, username: str, since: str | None = None, until: str | None = None, project_ids: list[int] | None = None) -> dict:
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
