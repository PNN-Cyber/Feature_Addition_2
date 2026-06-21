import concurrent.futures
import logging
import threading
import weakref
from datetime import datetime, timedelta, timezone

import dateutil.parser
from glabflow import fanout, on_http_error
from glabflow._errors import ForbiddenError
from glabflow._retry import make_retry

# Stronger retry for commit fetches: up to 6 attempts, wait up to 60 s (respects Retry-After).
_commit_retry = make_retry(attempts=6, wait_initial=2.0, wait_max=60.0, wait_exp_base=2.0)


class ProjectAccessError(ForbiddenError):
    """Raised when a project returns 403 Forbidden or 404 Not Found."""

logger = logging.getLogger(__name__)
_REGISTERED_REST_CACHES: set[weakref.ReferenceType] = set()


def register_rest_cache(cache) -> None:
    """Register a client rest cache so compatibility clear calls can flush it."""
    try:
        _REGISTERED_REST_CACHES.add(weakref.ref(cache))
    except TypeError:
        return

# Batch-scoped cache: raw commits keyed by (project_id, since, until).
# Cleared at the start of each batch run so interns that share the same project
# pay the API cost only once per batch instead of once per intern.
_raw_commits_cache: dict[tuple, list] = {}
_project_locks: dict[int, asyncio.Lock] = {}


def clear_commit_cache() -> None:
    """Clear all registered per-client REST caches used by commit fetching."""
    dead_refs = set()
    for cache_ref in _REGISTERED_REST_CACHES:
        cache = cache_ref()
        if cache is None:
            dead_refs.add(cache_ref)
            continue
        try:
            cache.clear()
        except Exception:
            continue
    _REGISTERED_REST_CACHES.difference_update(dead_refs)


def _author_terms_for_user(user: dict) -> list[str]:
    terms: list[str] = []
    for raw in (
        user.get("override_email"),
        user.get("global_email"),
        user.get("override_username"),
        user.get("global_username"),
        user.get("username"),
    ):
        value = str(raw or "").strip().lower()
        if value and value not in terms:
            terms.append(value)
    return terms


async def get_user_commits_async(client, user, projects, since=None, until=None):
    """
    Async fetches commits for a user across given projects.
    """
    all_commits = []
    project_commit_counts = {}
    seen_shas = set()
    # New logic for explicit group member matching
    override_email = user.get("override_email")
    override_username = user.get("override_username")

    if override_email or override_username:
        global_username = (override_username or "").lower()
        global_email = (override_email or "").lower()
    else:
        api_username = user.get("username")
        db_g_username = ""
        db_g_email = ""
        if api_username:
            try:
                from internship_activity_tracker.services import roster_service

                db_member = roster_service.get_member_by_username(api_username)
                if db_member:
                    db_g_username = db_member.get("global_username") or ""
                    db_g_email = db_member.get("global_email") or ""
            except Exception:
                pass

        global_username = (db_g_username or user.get("global_username") or "").lower()
        global_email = (db_g_email or user.get("global_email") or "").lower()
    author_terms = _author_terms_for_user(user)
    ist = timezone(timedelta(hours=5, minutes=30))

    morn_start = datetime.strptime("09:00", "%H:%M").time()
    morn_end = datetime.strptime("12:29", "%H:%M").time()
    aft_start = datetime.strptime("12:30", "%H:%M").time()
    aft_end = datetime.strptime("17:00", "%H:%M").time()

    stats = {
        "total": 0,
        "morning_commits": 0,
        "afternoon_commits": 0,
    }

    async def _fetch_project_commits(project):
        pid = project.get("id")
        pname = project.get("name_with_namespace")
        if not author_terms:
            return {"pid": pid, "commits": [], "count": 0, "error": None}

        try:
            try:
                raw = await _fetch_project_commits_typed(client, pid, author_terms, since, until)
            except ProjectAccessError:
                logger.debug(f"[commits] Project {pid} is inaccessible (403/404), skipping")
                return {"pid": pid, "commits": [], "count": 0, "error": None}
            commits_data = raw or []

            p_commits = []
            v_count = 0
            p_seen = set()

            for c in commits_data or []:
                sha = c.id
                if not sha or sha in p_seen:
                    continue

                c_author_name = (c.author_name or "").lower()
                c_author_email = (c.author_email or "").lower()

                is_match = False
                if global_email and c_author_email == global_email:
                    is_match = True
                elif global_username and c_author_name == global_username:
                    is_match = True

                if is_match:
                    p_seen.add(sha)
                    v_count += 1
                    p_commits.append(
                        {
                            "sha": sha,
                            "pname": pname,
                            "title": c.title,
                            "created_at": c.authored_date or c.created_at,
                            "author_name": c.author_name,
                            "short_id": c.short_id,
                            "web_url": c.web_url,
                        }
                    )
            return {"pid": pid, "commits": p_commits, "count": v_count, "error": None}
        except Exception as e:
            return {"pid": pid, "commits": [], "count": 0, "error": str(e)}

    async def _aiter_projects():
        for p in projects:
            yield p

    results = []
    async for result in fanout(_aiter_projects(), _fetch_project_commits, concurrency=5):
        results.append(result)

    for res in results:
        pid = res["pid"]
        project_commit_counts[pid] = res["count"]
        if res["error"]:
            continue

        for c in res["commits"]:
            sha = c["sha"]
            if sha in seen_shas:
                continue
            seen_shas.add(sha)
            stats["total"] += 1

            created_at_str = c["created_at"]
            try:
                dt = dateutil.parser.isoparse(created_at_str)
                if dt.tzinfo is None:
                    dt = dt.replace(tzinfo=timezone.utc)
                dt_ist = dt.astimezone(ist)
                date_str = dt_ist.strftime("%Y-%m-%d")
                time_str = dt_ist.strftime("%H:%M:%S")
                t_obj = dt_ist.time()

                slot = "Other"
                if t_obj >= morn_start and t_obj <= morn_end:
                    slot = "Morning"
                    stats["morning_commits"] += 1
                elif t_obj >= aft_start and t_obj <= aft_end:
                    slot = "Afternoon"
                    stats["afternoon_commits"] += 1
            except Exception:
                date_str = created_at_str.split("T")[0] if created_at_str else "N/A"
                time_str = "N/A"
                slot = "N/A"

            all_commits.append(
                {
                    "project_name": c["pname"],
                    "message": c["title"],
                    "date": date_str,
                    "time": time_str,
                    "slot": slot,
                    "author_name": c["author_name"],
                    "short_id": c["short_id"],
                    "web_url": c["web_url"],
                }
            )

    return all_commits, project_commit_counts, stats


@on_http_error(ProjectAccessError, status_code=(403, 404))
async def _fetch_project_commits_typed(
    client,
    pid: int,
    author_terms: list[str],
    since: str | None = None,
    until: str | None = None,
) -> list:
    """Fetch commits via glabflow typed API (all branches). Returns list[Commit] structs."""
    gl = await client._ensure_rest_client()
    base_params: dict = {"all": "true", "with_stats": "false"}
    if since:
        base_params["since"] = since
    if until:
        base_params["until"] = until

    async def _collect_for_term(author_term: str) -> list:
        params = {**base_params, "author": author_term}

        @_commit_retry
        async def _collect():
            results = []
            async for commit in gl.commits.stream_for_project(pid, **params):
                results.append(commit)
            return results

        return await _collect()

    deduped: list = []
    seen_ids: set[str] = set()
    for author_term in author_terms:
        results = await _collect_for_term(author_term)
        for commit in results:
            sha = getattr(commit, "id", None)
            if not sha or sha in seen_ids:
                continue
            seen_ids.add(sha)
            deduped.append(commit)
    return deduped


def get_user_commits(client, user, projects, since=None, until=None):
    """
    Fetches all commits from the given list of projects and matches them to the user.
    Uses ThreadPoolExecutor to run API calls in parallel.
    """
    all_commits = []
    # Project ID -> count mapping for tests
    project_counts = {}
    commit_slots = {"Morning": 0, "Afternoon": 0, "Other": 0}
    seen_shas = set()
    shas_lock = threading.Lock()

    # New logic for explicit group member matching
    override_email = user.get("override_email")
    override_username = user.get("override_username")

    if override_email or override_username:
        global_username = str(override_username or "").lower()
        global_email = str(override_email or "").lower()
    else:
        api_username = user.get("username")
        db_g_username = ""
        db_g_email = ""
        if api_username:
            try:
                from internship_activity_tracker.services import roster_service

                db_member = roster_service.get_member_by_username(api_username)
                if db_member:
                    db_g_username = db_member.get("global_username") or ""
                    db_g_email = db_member.get("global_email") or ""
            except Exception:
                pass

        global_username = str(db_g_username or user.get("global_username") or "").lower()
        global_email = str(db_g_email or user.get("global_email") or "").lower()

    date_params = {}
    if since:
        date_params["since"] = since
    if until:
        date_params["until"] = until

    def process_project(project):
        p_commits = []
        pid = project.get("id")
        try:
            items = client._get_paginated(
                f"/projects/{pid}/repository/commits",
                params={**date_params, "all": "true"},
                per_page=100,
                max_pages=50,
            )
            count = 0
            for item in items:
                author_name = str(item.get("author_name", "")).lower()
                author_email = str(item.get("author_email", "")).lower()
                sha = item.get("id")

                match = False
                if global_email and author_email == global_email:
                    match = True
                elif global_username and author_name == global_username:
                    match = True

                if match:
                    with shas_lock:
                        if sha not in seen_shas:
                            seen_shas.add(sha)
                            should_add = True
                        else:
                            should_add = False

                    if should_add:
                        count += 1
                        timestamp_str = item.get("authored_date") or item.get("created_at")
                        try:
                            dt = dateutil.parser.parse(timestamp_str)
                            if dt.tzinfo is None:
                                dt = dt.replace(tzinfo=timezone.utc)
                            ist_dt = dt.astimezone(timezone(timedelta(hours=5, minutes=30)))

                            hour = ist_dt.hour
                            slot = "Other"
                            if 9 <= hour < 13:
                                slot = "Morning"
                            elif 14 <= hour < 18:
                                slot = "Afternoon"
                            time_str = ist_dt.strftime("%H:%M:%S")
                        except Exception:
                            slot = "N/A"
                            time_str = "N/A"
                            ist_dt = None

                        p_commits.append(
                            {
                                "project_name": project.get("name") or project.get("name_with_namespace"),
                                "message": item.get("message"),
                                "date": ist_dt.strftime("%Y-%m-%d") if ist_dt else "N/A",
                                "time": time_str,
                                "slot": slot,
                                "sha": sha,
                                "author_name": item.get("author_name"),
                                "web_url": (project.get("web_url") or "") + f"/-/commit/{sha}"
                                if project.get("web_url") or project.get("id")
                                else "",
                            }
                        )
            return pid, p_commits, count
        except Exception:
            return pid, [], 0

    with concurrent.futures.ThreadPoolExecutor(max_workers=10) as executor:
        future_to_proj = {executor.submit(process_project, p): p for p in projects}
        for future in concurrent.futures.as_completed(future_to_proj):
            pid, res, p_count = future.result()
            all_commits.extend(res)
            if pid:
                project_counts[pid] = p_count

    for c in all_commits:
        if c["slot"] in commit_slots:
            commit_slots[c["slot"]] += 1

    total = len(all_commits)
    commit_stats = {
        "total": total,
        "morning_commits": commit_slots["Morning"],
        "afternoon_commits": commit_slots["Afternoon"],
        "morning_pct": round((commit_slots["Morning"] / total * 100), 1) if total > 0 else 0,
        "afternoon_pct": round((commit_slots["Afternoon"] / total * 100), 1) if total > 0 else 0,
    }

    return all_commits, project_counts, commit_stats
