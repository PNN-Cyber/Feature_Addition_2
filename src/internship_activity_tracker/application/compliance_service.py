from __future__ import annotations

import asyncio
from datetime import date as _date
from typing import Any

from internship_activity_tracker.infrastructure.corpus.client import CorpusClient
from internship_activity_tracker.infrastructure.gitlab import (
    batch as batch_engine,
)
from internship_activity_tracker.infrastructure.gitlab import (
    issues,
    merge_requests,
    users,
)
from internship_activity_tracker.infrastructure.gitlab.bridge import run_on_loop
from internship_activity_tracker.infrastructure.gitlab.timelogs import (
    fetch_user_timelogs_from_projects_async,
    fetch_user_timelogs_graphql,
)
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


def _store_commit_payload(
    browser_session,
    username: str,
    payload: dict[str, Any],
    since: str | None = None,
    until: str | None = None,
    project_ids: list[int] | None = None,
) -> None:
    if browser_session is None:
        return
    with browser_session.compliance_snapshot_lock:
        snapshot = dict(browser_session.compliance_snapshot)
        if not snapshot or not _snapshot_matches(snapshot, username, since=since, until=until, project_ids=project_ids):
            snapshot = _build_snapshot_key(username, since=since, until=until, project_ids=project_ids)
        snapshot["commits_payload"] = payload
        browser_session.compliance_snapshot = snapshot


def _store_profile_payload(
    browser_session,
    username: str,
    payload: dict[str, Any],
    since: str | None = None,
    until: str | None = None,
    project_ids: list[int] | None = None,
) -> None:
    if browser_session is None:
        return
    data = payload.get("data") or {}
    user_obj = data.get("user") or {}
    projects = data.get("projects") or {}
    if not user_obj or not projects:
        return
    _store_compliance_snapshot(
        browser_session,
        username,
        user_obj,
        projects,
        since=since,
        until=until,
        project_ids=project_ids,
    )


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


def _parse_profile_date(val: str | None, default: _date) -> _date:
    if not val:
        return default
    try:
        return _date.fromisoformat(str(val)[:10])
    except Exception:
        return default


async def _fetch_timelogs_for_profile(
    client,
    username: str,
    since: str | None,
    until: str | None,
    user_id: int | None = None,
    all_projs: list[dict] | None = None,
) -> list[dict]:
    """GraphQL-first timelog fetch for the compliance profile; falls back to REST.

    GraphQL timelogs require admin access for non-self users, so we always fall
    back to the REST endpoint when GraphQL returns nothing (not just on exception).
    """
    start = _parse_profile_date(since, _date(2000, 1, 1))
    end = _parse_profile_date(until, _date.today())
    timelogs: list[dict] = []
    try:
        timelogs = await fetch_user_timelogs_graphql(client, username, start, end)
    except Exception:
        pass
    # Fall back to REST when GraphQL returned empty — common for non-admin tokens
    if not timelogs and user_id is not None and all_projs is not None:
        timelogs = await fetch_user_timelogs_from_projects_async(
            client, user_id, all_projs, start, end, username=username
        )
    return timelogs


def _attach_timelogs(mrs: list[dict], issues_list: list[dict], timelogs: list[dict]) -> None:
    """Group timelogs by MR/issue integer id and attach them in-place.

    Handles both GraphQL-normalized dicts (merge_request_id / issue_id keys) and
    raw REST dicts (nested merge_request.id / issue.id objects).
    """
    mr_logs: dict[int, list[dict]] = {}
    issue_logs: dict[int, list[dict]] = {}

    for tl in timelogs:
        entry = {
            "time_spent": tl.get("time_spent") or 0,
            "spent_at": tl.get("spent_at"),
            "summary": tl.get("summary"),
        }
        # GraphQL format: merge_request_id; REST format: merge_request.id
        mr_id = tl.get("merge_request_id") or (tl.get("merge_request") or {}).get("id")
        if mr_id:
            mr_logs.setdefault(int(mr_id), []).append(entry)
        # GraphQL format: issue_id; REST format: issue.id
        issue_id = tl.get("issue_id") or (tl.get("issue") or {}).get("id")
        if issue_id:
            issue_logs.setdefault(int(issue_id), []).append(entry)

    for mr in mrs:
        mid = int(mr.get("id") or 0)
        embedded = mr.get("timelogs") or []  # already extracted from glabflow-native MR query
        from_flat = mr_logs.get(mid, [])
        if embedded and from_flat:
            seen = {(t["time_spent"], t["spent_at"]) for t in embedded}
            extra = [t for t in from_flat if (t["time_spent"], t["spent_at"]) not in seen]
            mr["timelogs"] = embedded + extra
        else:
            mr["timelogs"] = embedded or from_flat
    for issue in issues_list:
        issue["timelogs"] = issue_logs.get(int(issue.get("id") or 0), [])


async def _get_gitlab_profile_async(
    client,
    username: str,
    browser_session=None,
    since: str | None = None,
    until: str | None = None,
    project_ids: list[int] | None = None,
) -> dict:
    username = username.strip()
    result: dict[str, Any] = {"username": username, "status": "Success", "error": None, "data": {}}
    if not username:
        return {"username": username, "status": "Error", "error": "Username is required.", "data": {}}

    try:
        # Call 1 — single GraphQL query: user info + projects + groups
        user_obj, projs, user_groups = await users.get_user_profile_combined_async(client, username)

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

        # Calls 2 + 3 + 4 — MRs, issues, and timelogs fetched in parallel
        (user_mrs, mr_stats), (user_issues, issue_stats), raw_timelogs = await asyncio.gather(
            merge_requests.get_user_mrs_async(
                client, user_id, username=username, since=since, until=until, project_ids=project_ids
            ),
            issues.get_user_issues_async(
                client, user_id, username=username, since=since, until=until, project_ids=project_ids
            ),
            _fetch_timelogs_for_profile(
                client, username, since, until, user_id=user_id, all_projs=projs.get("all", [])
            ),
        )

        # Attach timelog entries to each MR and issue by integer id
        _attach_timelogs(user_mrs, user_issues, raw_timelogs)

        result["data"] = {
            "user": user_obj,
            "projects": projs,
            "groups": user_groups,
            "mrs": user_mrs,
            "mr_stats": mr_stats,
            "issues": user_issues,
            "issue_stats": issue_stats,
            "timelogs": raw_timelogs,
        }
        _store_compliance_snapshot(
            browser_session, username, user_obj, projs, since=since, until=until, project_ids=project_ids
        )
    except Exception as exc:
        result["status"] = "Error"
        result["error"] = str(exc)

    return result


def get_gitlab_profile(
    client,
    username: str,
    browser_session=None,
    since: str | None = None,
    until: str | None = None,
    project_ids: list[int] | None = None,
) -> dict:
    profile = run_on_loop(
        _get_gitlab_profile_async(
            client, username, browser_session=browser_session, since=since, until=until, project_ids=project_ids
        ),
        timeout=120,
    )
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
    cached_payload = (snapshot or {}).get("commits_payload")
    if isinstance(cached_payload, dict) and cached_payload.get("username"):
        return cached_payload
    payload = batch_engine.fetch_user_commits_only(
        client,
        username,
        since=since,
        until=until,
        project_ids=project_ids,
        cached_user_obj=snapshot.get("user_obj") if snapshot else None,
        cached_projects=snapshot.get("projects") if snapshot else None,
    )
    _store_commit_payload(browser_session, username, payload, since=since, until=until, project_ids=project_ids)
    return payload


def get_corpus_files(
    corpus_token: str,
    username: str,
    *,
    since: str | None = None,
    until: str | None = None,
) -> dict[str, list[dict[str, Any]]]:
    client = CorpusClient()
    client.token = corpus_token
    records = client.fetch_records(username.strip(), start_date=since, end_date=until)
    return client.extract_all_media(records)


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
    client,
    username: str,
    since: str | None = None,
    until: str | None = None,
    project_ids: list[int] | None = None,
    *,
    browser_session=None,
    corpus_token: str | None = None,
    corpus_username: str | None = None,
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
    commits_payload = _build_commits_payload_from_profile(profile, username)
    if profile.get("status") == "Success":
        readme_username = str((profile_data.get("user") or {}).get("username") or username).strip()
        profile_data["profile_readme"] = profile_service.check_profile_readme(client, readme_username)
        if corpus_token:
            resolved_corpus_username = (corpus_username or "").strip() or username
            profile_data["corpus_files"] = get_corpus_files(
                corpus_token,
                resolved_corpus_username,
                since=since,
                until=until,
            )
        _store_profile_payload(
            browser_session,
            username,
            profile,
            since=since,
            until=until,
            project_ids=project_ids,
        )
        _store_commit_payload(
            browser_session,
            username,
            commits_payload,
            since=since,
            until=until,
            project_ids=project_ids,
        )

    return {
        "profile": profile,
        "commits": commits_payload,
    }
