from __future__ import annotations

import asyncio
import logging
import time
from contextlib import suppress
from datetime import date as _date
from typing import Any

from internship_activity_tracker.infrastructure.corpus.client import CorpusClient
from internship_activity_tracker.infrastructure.gitlab import (
    batch as batch_engine,
)
from internship_activity_tracker.infrastructure.gitlab import (
    commits as _commits,
)
from internship_activity_tracker.infrastructure.gitlab import (
    issues,
    merge_requests,
    users,
)
from internship_activity_tracker.infrastructure.gitlab.bridge import run_on_loop
from internship_activity_tracker.infrastructure.gitlab.timelogs import (
    aggregate_daily_time_categorized,
    build_daily_time_from_time_stats,
    fetch_user_timelogs_from_projects_async,
    fetch_user_timelogs_graphql,
)
from internship_activity_tracker.services.profile import service as profile_service

logger = logging.getLogger(__name__)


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

    def _tl_key(t: dict) -> tuple:
        # Normalize spent_at to date-only prefix so GraphQL ISO datetimes
        # ("2025-06-01T10:00:00.000Z") and REST date strings ("2025-06-01") match.
        return (t.get("time_spent") or 0, str(t.get("spent_at") or "")[:10])

    for mr in mrs:
        mid = int(mr.get("id") or 0)
        embedded = mr.get("timelogs") or []  # fetched directly from GraphQL per-MR
        mr["timelogs"] = embedded or mr_logs.get(mid, [])
    for issue in issues_list:
        iid = int(issue.get("id") or 0)
        embedded = issue.get("timelogs") or []
        from_flat = issue_logs.get(iid, [])
        if embedded and from_flat:
            seen = {_tl_key(t) for t in embedded}
            extra = [t for t in from_flat if _tl_key(t) not in seen]
            issue["timelogs"] = embedded + extra
        else:
            issue["timelogs"] = embedded or from_flat


async def _get_gitlab_profile_async(
    client,
    username: str,
    browser_session=None,
    since: str | None = None,
    until: str | None = None,
    project_ids: list[int] | None = None,
) -> dict:
    username = username.strip()
    result = {"username": username, "status": "Success", "error": None, "data": {}}
    if not username:
        return {"username": username, "status": "Error", "error": "Username is required.", "data": {}}

    try:
        t_profile_start = time.time()
        # Call 1 — single GraphQL query: user info + projects + groups
        user_obj, projs, user_groups = await users.get_user_profile_combined_async(client, username)
        t_combined = time.time()
        logger.info("[Compliance/%s] profile_combined time=%.2fs", username, t_combined - t_profile_start)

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

        async def _run_profile_stage(label: str, awaitable):
            started_at = time.time()
            try:
                return await awaitable, time.time() - started_at, None
            except Exception as exc:
                return None, time.time() - started_at, exc

        t_parallel_start = time.time()
        mr_task = asyncio.create_task(
            _run_profile_stage(
                "mrs",
                merge_requests.get_user_mrs_async(
                    client, user_id, username=username, since=since, until=until, project_ids=project_ids
                ),
            )
        )
        issue_task = asyncio.create_task(
            _run_profile_stage(
                "issues",
                issues.get_user_issues_async(
                    client, user_id, username=username, since=since, until=until, project_ids=project_ids
                ),
            )
        )

        (mr_result, mr_duration, mr_exc), (issue_result, issue_duration, issue_exc) = await asyncio.gather(
            mr_task,
            issue_task,
        )

        logger.info("[Compliance/%s] profile_mrs time=%.2fs", username, mr_duration)
        logger.info("[Compliance/%s] profile_issues time=%.2fs", username, issue_duration)

        if mr_exc is not None:
            logger.warning("[Compliance/%s] MR fetch failed, using empty fallback", username, exc_info=mr_exc)
            user_mrs, mr_stats = [], {"total": 0, "merged": 0, "opened": 0, "assigned": 0}
        else:
            # pyrefly: ignore [not-iterable]
            user_mrs, mr_stats = mr_result

        if issue_exc is not None:
            logger.warning("[Compliance/%s] issue fetch failed, using empty fallback", username, exc_info=issue_exc)
            user_issues, issue_stats = [], {"total": 0, "opened": 0, "closed": 0, "assigned": 0}
        else:
            # pyrefly: ignore [not-iterable]
            user_issues, issue_stats = issue_result

        t_parallel_done = time.time()
        logger.info("[Compliance/%s] profile_parallel time=%.2fs", username, t_parallel_done - t_parallel_start)

        # Attach timelog entries to each MR and issue by integer id
        t_attach_start = time.time()
        raw_timelogs: list[dict[str, Any]] = []
        _attach_timelogs(user_mrs, user_issues, raw_timelogs)
        t_attach_done = time.time()
        logger.info("[Compliance/%s] profile_attach_timelogs time=%.2fs", username, t_attach_done - t_attach_start)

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
        t_snapshot_start = time.time()
        _store_compliance_snapshot(
            browser_session, username, user_obj, projs, since=since, until=until, project_ids=project_ids
        )
        t_snapshot_done = time.time()
        logger.info("[Compliance/%s] profile_snapshot time=%.2fs", username, t_snapshot_done - t_snapshot_start)
        logger.info("[Compliance/%s] profile_total time=%.2fs", username, t_snapshot_done - t_profile_start)
    except Exception as exc:
        result["status"] = "Error"
        # pyrefly: ignore [bad-assignment]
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


def _extract_commits_from_result(profile_result: dict, username: str) -> dict:
    data = profile_result.get("data") or {}
    return {
        "username": profile_result.get("username") or username,
        "status": profile_result.get("status") or "Error",
        "error": profile_result.get("error"),
        "commits": data.get("commits") or [],
        "commit_stats": data.get("commit_stats") or {},
    }


def _empty_corpus_files() -> dict[str, list[dict[str, Any]]]:
    return {"audio": [], "image": [], "video": [], "file": []}


async def _cancel_background_task(task: asyncio.Task | None) -> None:
    if task is None:
        return
    task.cancel()
    with suppress(asyncio.CancelledError):
        await task


def _candidate_commit_projects(
    all_projects: list[dict[str, Any]],
    *,
    project_ids: list[int] | None = None,
    user_mrs: list[dict[str, Any]] | None = None,
    user_issues: list[dict[str, Any]] | None = None,
    raw_timelogs: list[dict[str, Any]] | None = None,
) -> tuple[list[dict[str, Any]], list[dict[str, Any]], bool]:
    all_projects = list(all_projects or [])
    projects_by_id = {project.get("id"): project for project in all_projects if project.get("id") is not None}

    if project_ids is not None:
        pid_set = set(project_ids)
        selected = [p for p in all_projects if p.get("id") in pid_set]
        existing_ids = {p.get("id") for p in selected}
        missing_ids = [pid for pid in project_ids if pid not in existing_ids]
        return selected, [{"id": pid} for pid in missing_ids], True

    candidate_ids: list[int] = []

    def _add_pid(value: Any) -> None:
        if isinstance(value, int) and value not in candidate_ids:
            candidate_ids.append(value)

    for mr in user_mrs or []:
        _add_pid(mr.get("project_id"))
    for issue in user_issues or []:
        _add_pid(issue.get("project_id"))
    for timelog in raw_timelogs or []:
        _add_pid(timelog.get("project_id"))

    if not candidate_ids:
        return all_projects, [], False

    candidate_projects = [projects_by_id[pid] for pid in candidate_ids if pid in projects_by_id]
    missing_ids = [pid for pid in candidate_ids if pid not in projects_by_id]
    return candidate_projects, [{"id": pid} for pid in missing_ids], False


async def _get_user_detail_async(
    client,
    username: str,
    since: str | None = None,
    until: str | None = None,
    project_ids: list[int] | None = None,
    browser_session=None,
    corpus_token: str | None = None,
    corpus_username: str | None = None,
) -> dict:
    username = username.strip()
    t0 = time.time()

    async def _fetch_corpus_payload() -> tuple[dict[str, list[dict[str, Any]]], float]:
        started_at = time.time()
        if not corpus_token:
            return _empty_corpus_files(), 0.0
        resolved_corpus_username = (corpus_username or "").strip() or username
        try:
            payload = await asyncio.wait_for(
                asyncio.to_thread(
                    get_corpus_files,
                    corpus_token,
                    resolved_corpus_username,
                    since=since,
                    until=until,
                ),
                timeout=20,
            )
            return payload, time.time() - started_at
        except TimeoutError:
            logger.warning("[Compliance/%s] corpus_files timed out, using empty fallback", username)
        except Exception:
            logger.warning("[Compliance/%s] corpus_files failed, using empty fallback", username, exc_info=True)
        return _empty_corpus_files(), time.time() - started_at

    corpus_task = asyncio.create_task(_fetch_corpus_payload()) if corpus_token else None

    profile = await _get_gitlab_profile_async(
        client,
        username,
        browser_session=browser_session,
        since=since,
        until=until,
        project_ids=project_ids,
    )
    t1 = time.time()
    logger.info("[Compliance/%s] phase=profile time=%.2fs status=%s", username, t1 - t0, profile.get("status"))

    profile_data = profile.setdefault("data", {})
    corpus_duration = 0.0

    if profile.get("status") == "Success":
        user_obj = profile_data.get("user") or {}
        projs = profile_data.get("projects") or {}
        user_mrs = profile_data.get("mrs") or []
        user_issues = profile_data.get("issues") or []
        raw_timelogs = profile_data.get("timelogs") or []

        # Phase 2: Commits
        all_projs_list = list(projs.get("all", []))
        commit_projects, missing_project_refs, explicit_scope = _candidate_commit_projects(
            all_projs_list,
            project_ids=project_ids,
            user_mrs=user_mrs,
            user_issues=user_issues,
            raw_timelogs=raw_timelogs,
        )
        if missing_project_refs:
            extras = await asyncio.gather(
                *[
                    client._async_get(f"/projects/{project_ref['id']}", params={"simple": "true"})
                    for project_ref in missing_project_refs
                ],
                return_exceptions=True,
            )
            for p in extras:
                if isinstance(p, Exception) or not isinstance(p, dict):
                    continue
                if "id" in p:
                    commit_projects.append(p)

        candidate_project_count = len(commit_projects)
        fallback_used = False

        async def _fetch_timelogs_payload() -> tuple[list[dict[str, Any]], float]:
            started_at = time.time()
            try:
                timelogs = await _fetch_timelogs_for_profile(
                    client, username, since, until, user_id=user_obj.get("id"), all_projs=all_projs_list
                )
                return timelogs, time.time() - started_at
            except Exception:
                logger.warning("[Compliance/%s] timelog fetch failed, using empty fallback", username, exc_info=True)
                return [], time.time() - started_at

        async def _fetch_commits_payload() -> tuple[list[dict[str, Any]], dict[str, Any], float]:
            nonlocal fallback_used
            started_at = time.time()
            all_commits, commit_stats = await _commits.get_user_commits_async(
                client, user_obj, commit_projects, since=since, until=until
            )
            if not explicit_scope and not all_commits and candidate_project_count < len(all_projs_list):
                fallback_used = True
                logger.info(
                    "[Compliance/%s] commit_project_fallback candidate_projects=%d full_projects=%d",
                    username,
                    candidate_project_count,
                    len(all_projs_list),
                )
                all_commits, commit_stats = await _commits.get_user_commits_async(
                    client, user_obj, all_projs_list, since=since, until=until
                )
            return all_commits, commit_stats, time.time() - started_at

        async def _fetch_readme_payload() -> tuple[dict[str, Any], float]:
            readme_username = str(user_obj.get("username") or username).strip()
            started_at = time.time()
            try:
                payload = await asyncio.wait_for(
                    asyncio.to_thread(profile_service.check_profile_readme, client, readme_username),
                    timeout=15,
                )
                return payload, time.time() - started_at
            except TimeoutError:
                logger.warning("[Compliance/%s] profile_readme timed out, using fallback", username)
            except Exception:
                logger.warning("[Compliance/%s] profile_readme failed, using fallback", username, exc_info=True)
            return {"exists": False}, time.time() - started_at

        t2 = time.time()
        timelog_task = asyncio.create_task(_fetch_timelogs_payload())
        commits_task = asyncio.create_task(_fetch_commits_payload())
        readme_task = asyncio.create_task(_fetch_readme_payload())

        # Phase 3: Quality evaluation
        authored_issues = [i for i in user_issues if i.get("role") == "Author"]
        authored_mrs = [m for m in user_mrs if m.get("role") == "Authored"]
        issue_quality = client.batch_evaluate_issues_efficiently(authored_issues)
        mr_quality = client.batch_evaluate_mrs_efficiently(authored_mrs)

        # Phase 4: Time aggregations
        def _to_date(val, default):
            if not val:
                return default
            if isinstance(val, _date):
                return val
            try:
                return _date.fromisoformat(str(val)[:10])
            except Exception:
                return default

        t_since = _to_date(since, _date(2000, 1, 1))
        t_until = _to_date(until, _date.today())

        total_time_spent = 0
        try:
            raw_timelogs, timelog_duration = await timelog_task
            logger.info("[Compliance/%s] profile_timelogs time=%.2fs", username, timelog_duration)
            profile_data["timelogs"] = raw_timelogs
            t_attach_start = time.time()
            _attach_timelogs(user_mrs, user_issues, raw_timelogs)
            t_attach_done = time.time()
            logger.info("[Compliance/%s] phase=timelog_attach time=%.2fs", username, t_attach_done - t_attach_start)
            daily_times, daily_categorized, i_formal, m_formal, _ = aggregate_daily_time_categorized(
                raw_timelogs, user_issues, user_mrs
            )
            daily_times, daily_categorized = build_daily_time_from_time_stats(
                user_issues,
                user_mrs,
                client,
                t_since.isoformat(),
                t_until.isoformat(),
                existing_daily_times=daily_times,
                existing_categorized=daily_categorized,
                issue_formal_totals=i_formal,
                mr_formal_totals=m_formal,
            )
            total_time_spent = sum(daily_times.values())

            cat_totals = {"mrs_open": 0, "mrs_merged": 0, "issues_open": 0, "issues_closed": 0}
            for day_cats in daily_categorized.values():
                for k, v in day_cats.items():
                    if k in cat_totals:
                        cat_totals[k] += v

            item_time_list = []
            for mr in user_mrs:
                gid = mr.get("id")
                f_time = m_formal.get(gid, 0)
                ts_time = mr.get("time_stats", {}).get("total_time_spent", 0)
                total = max(f_time, ts_time)
                if total > 0:
                    item_time_list.append(
                        {
                            "id": f"!{mr.get('iid')}",
                            "title": mr.get("title"),
                            "seconds": int(total),
                            "type": "mr",
                            "state": mr.get("state"),
                            "url": mr.get("web_url"),
                        }
                    )
            for iss in user_issues:
                gid = iss.get("id")
                f_time = i_formal.get(gid, 0)
                ts_time = iss.get("time_stats", {}).get("total_time_spent", 0)
                total = max(f_time, ts_time)
                if total > 0:
                    item_time_list.append(
                        {
                            "id": f"#{iss.get('iid')}",
                            "title": iss.get("title"),
                            "seconds": int(total),
                            "type": "issue",
                            "state": iss.get("state"),
                            "url": iss.get("web_url"),
                        }
                    )

            profile_data["time_breakdown"] = cat_totals
            profile_data["daily_time_spent"] = dict(daily_times)
            profile_data["daily_time_categorized"] = dict(daily_categorized)
            profile_data["item_time_breakdown"] = item_time_list
        except Exception as te:
            logger.error("[Compliance/%s] Time aggregation failed: %s", username, te)

        t3 = time.time()
        logger.info("[Compliance/%s] phase=quality+time time=%.2fs", username, t3 - t2)

        profile_data["issue_quality"] = issue_quality
        profile_data["mr_quality"] = mr_quality
        profile_data["total_time_spent_seconds"] = total_time_spent
        commit_result, readme_result = await asyncio.gather(
            commits_task,
            readme_task,
        )
        if corpus_task is not None:
            corpus_files_payload, corpus_duration = await corpus_task
        else:
            corpus_files_payload, corpus_duration = _empty_corpus_files(), 0.0
        all_commits, commit_stats, commit_duration = commit_result
        readme_payload, readme_duration = readme_result
        t5 = time.time()
        logger.info("[Compliance/%s] phase=overlap time=%.2fs", username, t5 - t2)
        logger.info(
            "[Compliance/%s] phase=commits time=%.2fs commits=%d candidate_projects=%d full_projects=%d fallback=%s",
            username,
            commit_duration,
            len(all_commits),
            candidate_project_count,
            len(all_projs_list),
            fallback_used,
        )
        logger.info("[Compliance/%s] phase=readme time=%.2fs", username, readme_duration)
        if corpus_token:
            logger.info("[Compliance/%s] phase=corpus time=%.2fs", username, corpus_duration)

        profile_data["commits"] = all_commits
        profile_data["commit_stats"] = commit_stats
        profile_data["profile_readme"] = readme_payload
        if corpus_token:
            profile_data["corpus_files"] = corpus_files_payload
        commits_payload = _extract_commits_from_result(profile, username)

        # Phase 7 — Snapshot storage (non-fatal)
        try:
            _store_profile_payload(
                browser_session, username, profile, since=since, until=until, project_ids=project_ids
            )
            _store_commit_payload(
                browser_session, username, commits_payload, since=since, until=until, project_ids=project_ids
            )
        except Exception:
            logger.warning("[Compliance/%s] snapshot storage failed", username)
        t8 = time.time()
        logger.info("[Compliance/%s] phase=snapshot time=%.2fs", username, t8 - t5)
    else:
        await _cancel_background_task(corpus_task)
        commits_payload = _extract_commits_from_result(profile, username)
        t8 = time.time()

    logger.info("[Compliance/%s] total_time=%.2fs", username, t8 - t0)
    logger.info(
        "[Compliance/%s] summary profile=%.2fs commits=%.2fs corpus=%.2fs total=%.2fs graphql_init=%.2fs rest_init=%.2fs",
        username,
        t1 - t0,
        commits_payload.get("commit_stats", {}).get("fetch_time_seconds", 0.0),
        corpus_duration,
        t8 - t0,
        getattr(client, "_last_graphql_init_total_seconds", 0.0),
        getattr(client, "_last_rest_init_total_seconds", 0.0),
    )

    return {
        "profile": profile,
        "commits": commits_payload,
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
    return run_on_loop(
        _get_user_detail_async(
            client,
            username,
            since=since,
            until=until,
            project_ids=project_ids,
            browser_session=browser_session,
            corpus_token=corpus_token,
            corpus_username=corpus_username,
        ),
        timeout=120,
    )


def get_batch_readme_compliance(
    session,
    actor,
    client,
    batch_id: int,
    browser_session=None,
    refresh: bool = False,
) -> dict[str, Any]:
    """Retrieve the profile README compliance status for all interns in a batch concurrently."""
    from internship_activity_tracker.application.batch_service import list_batch_users

    # Load users for the batch (list_batch_users performs batch access verification)
    users_list = list_batch_users(session, actor, batch_id)
    interns = [u for u in users_list if u.get("role") == "intern"]

    if not interns:
        return {
            "total": 0,
            "completed": 0,
            "percentage": 0.0,
            "interns": [],
        }

    # Check cache if not forcing refresh
    if browser_session is not None and not refresh:
        with browser_session.readme_compliance_cache_lock:
            if batch_id in browser_session.readme_compliance_cache:
                return browser_session.readme_compliance_cache[batch_id]

    # Concurrent async runner using the background bridge loop
    async def _check_all_readmes_async():
        async def _check_single(intern: dict) -> dict:
            username = (intern.get("gitlab_username") or "").strip()
            if not username:
                return {
                    "id": intern["id"],
                    "name": intern["name"],
                    "gitlab_username": "",
                    "exists": False,
                    "url": None,
                    "docs_url": "https://docs.gitlab.com/ee/user/profile/#add-a-profile-readme",
                }
            try:
                # Reuse existing check_profile_readme synchronous function via asyncio.to_thread
                payload = await asyncio.wait_for(
                    asyncio.to_thread(profile_service.check_profile_readme, client, username),
                    timeout=15,
                )
                exists = payload.get("exists", False)
                return {
                    "id": intern["id"],
                    "name": intern["name"],
                    "gitlab_username": username,
                    "exists": exists,
                    "url": payload.get("url") if exists else None,
                    "docs_url": None if exists else "https://docs.gitlab.com/ee/user/profile/#add-a-profile-readme",
                }
            except Exception as exc:
                logger.warning("[BatchReadmeCompliance] Failed checking README for %s: %s", username, exc)
                return {
                    "id": intern["id"],
                    "name": intern["name"],
                    "gitlab_username": username,
                    "exists": False,
                    "url": None,
                    "docs_url": "https://docs.gitlab.com/ee/user/profile/#add-a-profile-readme",
                }

        tasks = [_check_single(intern) for intern in interns]
        return await asyncio.gather(*tasks)

    # Run the concurrent check coroutine synchronously using the global bridge
    interns_results = run_on_loop(_check_all_readmes_async(), timeout=120)

    total = len(interns)
    completed = sum(1 for item in interns_results if item["exists"])
    percentage = round((completed / total) * 100.0, 2) if total > 0 else 0.0

    payload = {
        "total": total,
        "completed": completed,
        "percentage": percentage,
        "interns": interns_results,
    }

    # Store in session cache
    if browser_session is not None:
        with browser_session.readme_compliance_cache_lock:
            browser_session.readme_compliance_cache[batch_id] = payload

    return payload
