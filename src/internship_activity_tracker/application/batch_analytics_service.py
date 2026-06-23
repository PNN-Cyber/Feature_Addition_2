from __future__ import annotations

import concurrent.futures as cf
import json
from typing import Generator

from internship_activity_tracker.application import user_service
from internship_activity_tracker.infrastructure.gitlab import batch as batch_engine


def resolve_projects(client, project_paths: list[str]) -> dict:
    resolved, failed = batch_engine.resolve_project_paths(client, project_paths)
    return {"resolved": resolved, "failed": failed}


def _filter_usernames(usernames: list[str], allowed_usernames: list[str] | None) -> list[str]:
    cleaned = [username.strip() for username in usernames if username.strip()]
    if allowed_usernames is None:
        return cleaned
    allowed = set(allowed_usernames)
    return [username for username in cleaned if username in allowed]


def _user_overrides(session, usernames: list[str]) -> dict[str, tuple[str | None, str | None]]:
    overrides: dict[str, tuple[str | None, str | None]] = {}
    for username in usernames:
        user = user_service.get_user_by_username(session, username)
        if not user:
            continue
        override_email = (user.get("global_email") or "").strip() or None
        override_username = (user.get("global_username") or "").strip() or None
        if override_email or override_username:
            overrides[username] = (override_email, override_username)
    return overrides


def profile_stream(
    session,
    client,
    usernames: list[str],
    *,
    allowed_usernames: list[str] | None,
    since: str | None,
    until: str | None,
    project_ids: list[int] | None,
) -> Generator[str, None, None]:
    clean_usernames = _filter_usernames(usernames, allowed_usernames)
    total = len(clean_usernames)
    overrides = _user_overrides(session, clean_usernames)

    futures = {
        batch_engine._GLOBAL_EXECUTOR.submit(
            batch_engine.process_single_user_no_commits,
            client,
            username,
            since,
            until,
            project_ids,
            *overrides.get(username, (None, None)),
        ): username
        for username in clean_usernames
    }

    current = 0
    try:
        for future in cf.as_completed(futures):
            current += 1
            username = futures[future]
            try:
                result = future.result() or {
                    "username": username,
                    "status": "Error",
                    "error": "Empty result returned",
                }
            except Exception as exc:  # pragma: no cover - stream safety
                result = {
                    "username": username,
                    "status": "Crash",
                    "error": str(exc),
                }

            yield f"data: {json.dumps({'type': 'progress', 'current': current, 'total': total, 'username': username, 'result': result})}\n\n"

        yield f"data: {json.dumps({'type': 'done', 'total_processed': total})}\n\n"
    except Exception as exc:  # pragma: no cover - stream safety
        yield f"data: {json.dumps({'type': 'error', 'message': str(exc)})}\n\n"


def commits_stream(
    session,
    client,
    usernames: list[str],
    *,
    allowed_usernames: list[str] | None,
    since: str | None,
    until: str | None,
    project_ids: list[int] | None,
) -> Generator[str, None, None]:
    clean_usernames = _filter_usernames(usernames, allowed_usernames)
    total = len(clean_usernames)
    overrides = _user_overrides(session, clean_usernames)

    futures = {
        batch_engine._GLOBAL_EXECUTOR.submit(
            batch_engine.fetch_user_commits_only,
            client,
            username,
            since,
            until,
            project_ids,
            *overrides.get(username, (None, None)),
        ): username
        for username in clean_usernames
    }

    current = 0
    try:
        for future in cf.as_completed(futures):
            current += 1
            username = futures[future]
            try:
                result = future.result() or {
                    "username": username,
                    "status": "Error",
                    "error": "Empty result",
                    "commits": [],
                    "commit_stats": {},
                }
            except Exception as exc:  # pragma: no cover - stream safety
                result = {
                    "username": username,
                    "status": "Crash",
                    "error": str(exc),
                    "commits": [],
                    "commit_stats": {},
                }

            yield f"data: {json.dumps({'type': 'progress', 'current': current, 'total': total, 'username': username, 'result': result})}\n\n"

        yield f"data: {json.dumps({'type': 'done', 'total_processed': total})}\n\n"
    except Exception as exc:  # pragma: no cover - stream safety
        yield f"data: {json.dumps({'type': 'error', 'message': str(exc)})}\n\n"


def combined_stream(
    session,
    client,
    usernames: list[str],
    *,
    allowed_usernames: list[str] | None,
    since: str | None,
    until: str | None,
    project_ids: list[int] | None,
) -> Generator[str, None, None]:
    clean_usernames = _filter_usernames(usernames, allowed_usernames)
    total = len(clean_usernames)
    overrides = _user_overrides(session, clean_usernames)
    empty_stats = {"total": 0, "morning_commits": 0, "afternoon_commits": 0}

    # Phase 1: profile (no commits) — collect raw results so phase 2 can reuse
    # the already-resolved user object and project list instead of re-fetching.
    phase1_results: dict[str, dict] = {}
    futures_p1 = {
        batch_engine._GLOBAL_EXECUTOR.submit(
            batch_engine.process_single_user_no_commits,
            client,
            username,
            since,
            until,
            project_ids,
            *overrides.get(username, (None, None)),
        ): username
        for username in clean_usernames
    }
    current = 0
    for future in cf.as_completed(futures_p1):
        current += 1
        username = futures_p1[future]
        try:
            result = future.result() or {"username": username, "status": "Error", "error": "Empty result returned"}
        except Exception as exc:
            result = {"username": username, "status": "Crash", "error": str(exc)}
        phase1_results[username] = result
        yield f"data: {json.dumps({'type': 'progress', 'phase': 'profile', 'current': current, 'total': total, 'username': username, 'result': result})}\n\n"

    # Phase 2: commits — reuse project list + user object stored by phase 1,
    # skipping the redundant get_user_profile_combined_async call.
    current = 0
    futures_p2: dict = {}
    for username in clean_usernames:
        p1 = phase1_results.get(username, {})
        if p1.get("status") == "Success":
            futures_p2[batch_engine._GLOBAL_EXECUTOR.submit(batch_engine.fetch_commits_for_result, client, p1)] = (
                username
            )

    for future in cf.as_completed(futures_p2):
        current += 1
        username = futures_p2[future]
        try:
            all_commits, commit_stats = future.result()
            result = {"username": username, "status": "Success", "commits": all_commits, "commit_stats": commit_stats}
        except Exception as exc:
            result = {
                "username": username,
                "status": "Crash",
                "error": str(exc),
                "commits": [],
                "commit_stats": dict(empty_stats),
            }
        yield f"data: {json.dumps({'type': 'progress', 'phase': 'commits', 'current': current, 'total': total, 'username': username, 'result': result})}\n\n"

    # Emit empty commits for users that failed phase 1 (no project list to fetch from)
    failed_usernames = [u for u in clean_usernames if phase1_results.get(u, {}).get("status") != "Success"]
    for username in failed_usernames:
        current += 1
        p1 = phase1_results.get(username, {})
        result = {
            "username": username,
            "status": p1.get("status", "Error"),
            "error": p1.get("error"),
            "commits": [],
            "commit_stats": dict(empty_stats),
        }
        yield f"data: {json.dumps({'type': 'progress', 'phase': 'commits', 'current': current, 'total': total, 'username': username, 'result': result})}\n\n"

    yield f"data: {json.dumps({'type': 'done', 'total_processed': total})}\n\n"
