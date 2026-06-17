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

# Batch-scoped cache: raw commits keyed by (project_id, since, until).
# Cleared at the start of each batch run so interns that share the same project
# pay the API cost only once per batch instead of once per intern.
# No per-project asyncio.Lock: the 4 executor threads each run their own event loop,
# so asyncio.Lock objects cannot safely be shared across threads. The GIL makes dict
# reads/writes thread-safe; an occasional duplicate fetch from two threads racing on the
# same cache key is harmless (both write identical data).
_raw_commits_cache: dict[tuple, list] = {}


def register_rest_cache(cache) -> None:
    """Register a client REST cache so clear_commit_cache() can flush it alongside the batch cache."""
    try:
        _REGISTERED_REST_CACHES.add(weakref.ref(cache))
    except TypeError:
        return


def _author_terms_for_user(user: dict) -> list[str]:
    """Build API-level author search terms from a user dict (for single-user API-filtered fetches)."""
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


def _resolve_identity(user: dict) -> tuple[str, str, str, str, str]:
    """
    Resolve all commit-author identity fields for a user.
    Returns (api_username, display_name, global_username, global_email, email_local).
    Priority: explicit overrides → roster DB → GitLab profile → GitLab username.
    """
    override_email = user.get("override_email")
    override_username = user.get("override_username")
    api_username = (user.get("username") or "").lower()
    display_name = (user.get("name") or "").lower()

    if override_email or override_username:
        global_username = (override_username or "").lower()
        global_email = (override_email or "").lower()
    else:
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
        global_username = (db_g_username or user.get("global_username") or api_username).lower()
        profile_email = (user.get("email") or user.get("public_email") or "").lower()
        global_email = (db_g_email or user.get("global_email") or profile_email).lower()

    email_local = global_email.split("@")[0] if global_email else ""
    return api_username, display_name, global_username, global_email, email_local


def _is_commit_match(
    api_username: str,
    display_name: str,
    global_username: str,
    global_email: str,
    email_local: str,
    author_name: str,
    author_email: str,
) -> bool:
    """Return True if a commit's author fields match any of the user's known identities."""
    if global_email and author_email == global_email:
        return True
    if display_name and author_name == display_name:
        return True
    if global_username and author_name == global_username:
        return True
    if api_username and author_email.startswith(f"{api_username}@"):
        return True
    if global_username and len(global_username) >= 4 and global_username in author_name:
        return True
    if email_local and len(email_local) >= 4 and (
        email_local in author_email or email_local in author_name
    ):
        return True
    return False


def clear_commit_cache() -> None:
    """Clear the per-batch project commit cache and all registered per-client REST caches."""
    _raw_commits_cache.clear()
    dead_refs = set()
    for cache_ref in list(_REGISTERED_REST_CACHES):
        cache = cache_ref()
        if cache is None:
            dead_refs.add(cache_ref)
            continue
        try:
            cache.clear()
        except Exception:
            continue
    _REGISTERED_REST_CACHES.difference_update(dead_refs)


async def get_user_commits_async(client, user, projects, since=None, until=None):
    """
    Async fetches commits for a user across given projects.
    """
    all_commits = []
    project_commit_counts = {}
    seen_shas = set()
    api_username, display_name, global_username, global_email, email_local = _resolve_identity(user)
    logger.info(
        "[commits] identity resolved: username=%s display_name=%s global_email=%s global_username=%s",
        api_username, display_name, global_email, global_username,
    )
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
        if not (global_email or global_username or display_name):
            return {"pid": pid, "commits": [], "count": 0, "error": None}

        try:
            cache_key = (pid, since, until)
            if cache_key not in _raw_commits_cache:
                try:
                    raw = await _fetch_project_commits_typed(client, pid, since=since, until=until)
                except ProjectAccessError:
                    logger.debug(f"[commits] Project {pid} is inaccessible (403/404), skipping")
                    _raw_commits_cache[cache_key] = []
                    return {"pid": pid, "commits": [], "count": 0, "error": None}
                _raw_commits_cache[cache_key] = raw or []
            commits_data = _raw_commits_cache[cache_key]

            p_commits = []
            v_count = 0
            p_seen = set()

            for c in commits_data or []:
                sha = c.id
                if not sha or sha in p_seen:
                    continue

                c_author_name = (c.author_name or "").lower()
                c_author_email = (c.author_email or "").lower()

                if _is_commit_match(api_username, display_name, global_username, global_email, email_local, c_author_name, c_author_email):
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
    author_terms: list[str] | None = None,
    since: str | None = None,
    until: str | None = None,
) -> list:
    """Fetch commits via glabflow typed API (all branches). Returns list[Commit] structs.

    Two modes:
    - author_terms provided → API-level filtering (one call per term, fewer bytes, good for
      single-user fetches where the result is not shared with other users).
    - author_terms omitted → fetch all commits unfiltered (caller must filter locally via
      _is_commit_match); result is safe to share in _raw_commits_cache across batch users.
    """
    gl = await client._ensure_rest_client()
    base_params: dict = {"all": "true", "with_stats": "false"}
    if since:
        base_params["since"] = since
    if until:
        base_params["until"] = until

    if author_terms:
        # API-level filtering: one paginated stream per author term, then deduplicate.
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
    else:
        # Full fetch — no author filter; caller filters locally. Safe to cache per (pid, since, until).
        @_commit_retry
        async def _collect_all():
            results = []
            async for commit in gl.commits.stream_for_project(pid, **base_params):
                results.append(commit)
            return results

        return await _collect_all()


def get_user_commits(client, user, projects, since=None, until=None):
    """
    Fetches all commits from the given list of projects and matches them to the user.
    Uses ThreadPoolExecutor to run API calls in parallel.
    """
    all_commits = []
    project_counts = {}
    commit_slots = {"Morning": 0, "Afternoon": 0, "Other": 0}
    seen_shas = set()
    shas_lock = threading.Lock()
    api_username, display_name, global_username, global_email, email_local = _resolve_identity(user)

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

                if _is_commit_match(api_username, display_name, global_username, global_email, email_local, author_name, author_email):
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
