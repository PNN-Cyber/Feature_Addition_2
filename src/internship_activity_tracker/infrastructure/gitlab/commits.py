import asyncio
import logging
import os
import threading
import time
import weakref
from datetime import datetime, timedelta, timezone

import dateutil.parser

try:
    from glabflow import fanout, on_http_error
    from glabflow._errors import ForbiddenError
    from glabflow._retry import make_retry
except Exception:  # pragma: no cover - optional dependency for local dev paths
    fanout = None
    on_http_error = None
    ForbiddenError = Exception
    make_retry = None

from internship_activity_tracker.infrastructure.gitlab.graphql_queries import GQL_MR_COMMITS

if make_retry is not None:
    _commit_retry = make_retry(attempts=3, wait_initial=1.0, wait_max=10.0, wait_exp_base=2.0)
else:
    _commit_retry = None

if on_http_error is None:

    def on_http_error(*_args, **_kwargs):
        def decorator(func):
            return func

        return decorator


# IST time-slot boundaries (module-level so they're not reconstructed per call).
_MORN_START = datetime.strptime("09:00", "%H:%M").time()
_MORN_END = datetime.strptime("12:29", "%H:%M").time()
_AFT_START = datetime.strptime("12:30", "%H:%M").time()
_AFT_END = datetime.strptime("17:00", "%H:%M").time()


def _slot_for_time(t) -> str:
    """Classify an IST datetime.time into Morning / Afternoon / Other."""
    if _MORN_START <= t <= _MORN_END:
        return "Morning"
    if _AFT_START <= t <= _AFT_END:
        return "Afternoon"
    return "Other"


# Bounded concurrency for per-project commit fetches — easy to tune.
COMMIT_FETCH_CONCURRENCY = max(1, int(os.getenv("GITLAB_COMMIT_FETCH_CONCURRENCY", "8")))


class ProjectAccessError(ForbiddenError):  # pyrefly: ignore [invalid-inheritance]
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


def _build_identity_buckets(user: dict) -> tuple[list[str], list[str], list[str]]:
    email_terms: list[str] = []
    for raw in (user.get("override_email"), user.get("global_email")):
        value = str(raw or "").strip().lower()
        if value and value not in email_terms:
            email_terms.append(value)

    username_terms: list[str] = []
    for raw in (user.get("override_username"), user.get("global_username")):
        value = str(raw or "").strip().lower()
        if value and value not in email_terms and value not in username_terms:
            username_terms.append(value)

    fallback_terms: list[str] = []
    api_username = str(user.get("username") or "").strip().lower()
    if api_username and api_username not in email_terms and api_username not in username_terms:
        fallback_terms.append(api_username)

    return email_terms, username_terms, fallback_terms


def _build_author_stages(user: dict) -> list[tuple[str, list[str]]]:
    email_terms, username_terms, fallback_terms = _build_identity_buckets(user)
    stages: list[tuple[str, list[str]]] = []
    if email_terms:
        stages.append(("email", email_terms))
    if username_terms:
        stages.append(("username", username_terms))
    if fallback_terms:
        stages.append(("fallback", fallback_terms))
    return stages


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
    if email_local and len(email_local) >= 4 and (email_local in author_email or email_local in author_name):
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


def _commits_stats(commit_list: list) -> dict:
    """Compute morning/afternoon/total stats from a commit list."""
    stats = {"total": len(commit_list), "morning_commits": 0, "afternoon_commits": 0}
    for c in commit_list:
        slot = c.get("slot")
        if slot == "Morning":
            stats["morning_commits"] += 1
        elif slot == "Afternoon":
            stats["afternoon_commits"] += 1
    return stats


def _merge_commits(primary: list, secondary: list) -> list:
    """Merge two commit lists, deduplicating by short_id. Primary entries take precedence."""
    seen = {c["short_id"] for c in primary}
    return primary + [c for c in secondary if c["short_id"] not in seen]


async def get_user_commits_from_mrs_async(
    client,
    mrs: list[dict],
    since: str | None = None,
    until: str | None = None,
) -> tuple[list[dict], dict]:
    """
    Extract commits from MR data using a two-path strategy:

    - MRs with <100 inline commits  → use already-fetched data, zero extra API calls.
    - MRs with exactly 100 commits  → may have been truncated; fetch the full list
                                       via GQL_MR_COMMITS concurrently (asyncio.gather).

    All commits come from the user's own authored MRs so no identity matching is needed.
    Date filtering is done client-side on authoredDate.
    """
    all_commits: list[dict] = []
    seen_shas: set[str] = set()
    ist = timezone(timedelta(hours=5, minutes=30))

    authored_mrs = [
        mr for mr in (mrs or []) if mr.get("role") in ("Authored", "Authored & Assigned") and mr.get("project_path")
    ]
    if not authored_mrs:
        return all_commits, _commits_stats(all_commits)

    since_dt: datetime | None = None
    until_dt: datetime | None = None
    if since:
        try:
            since_dt = dateutil.parser.isoparse(since)
            if since_dt.tzinfo is None:
                since_dt = since_dt.replace(tzinfo=timezone.utc)
        except Exception:
            pass
    if until:
        try:
            until_dt = dateutil.parser.isoparse(until)
            if until_dt.tzinfo is None:
                until_dt = until_dt.replace(tzinfo=timezone.utc)
        except Exception:
            pass

    def _node_to_commit(node: dict, pname: str) -> dict | None:
        """Convert a raw GraphQL commit node to the standard commit dict.
        Returns None if the commit is a duplicate or outside the date range."""
        sha = node.get("sha") or ""
        if not sha or sha in seen_shas:
            return None

        authored_date = node.get("authoredDate") or ""
        date_str, time_str, slot = "N/A", "N/A", "N/A"
        if authored_date:
            try:
                dt = dateutil.parser.isoparse(authored_date)
                if dt.tzinfo is None:
                    dt = dt.replace(tzinfo=timezone.utc)
                if since_dt and dt < since_dt:
                    return None
                if until_dt and dt > until_dt:
                    return None
                dt_ist = dt.astimezone(ist)
                date_str = dt_ist.strftime("%Y-%m-%d")
                time_str = dt_ist.strftime("%H:%M:%S")
                slot = _slot_for_time(dt_ist.time())
            except Exception:
                date_str = authored_date[:10] if authored_date else "N/A"

        seen_shas.add(sha)
        return {
            "project_name": pname,
            "message": node.get("title") or "",
            "date": date_str,
            "time": time_str,
            "slot": slot,
            "author_name": node.get("authorName") or "",
            "short_id": sha[:8],
            "web_url": node.get("webUrl") or "",
        }

    # Split MRs: inline (fits in 100) vs possibly truncated (hit the limit exactly)
    inline_mrs = [mr for mr in authored_mrs if len(mr.get("_commit_nodes") or []) < 100]
    truncated_mrs = [mr for mr in authored_mrs if len(mr.get("_commit_nodes") or []) == 100]

    # ── Path 1: inline MRs — zero extra API calls ─────────────────────────────
    for mr in inline_mrs:
        pname = mr["project_path"]
        for node in mr.get("_commit_nodes") or []:
            commit = _node_to_commit(node, pname)
            if commit:
                all_commits.append(commit)

    # ── Path 2: truncated MRs — full paginated fetch, all concurrent ──────────
    if truncated_mrs:
        try:
            gql = await client._ensure_graphql_client()
        except Exception as exc:
            logger.warning("[commits/gql] GraphQL client unavailable for truncated MRs: %s", exc)
            # Fall back to whatever inline data we have for these MRs
            for mr in truncated_mrs:
                for node in mr.get("_commit_nodes") or []:
                    commit = _node_to_commit(node, mr["project_path"])
                    if commit:
                        all_commits.append(commit)
        else:

            async def _fetch_full(mr: dict) -> list[tuple[dict, str]]:
                """Fetch all commits for one MR via paginated GQL_MR_COMMITS."""
                pname = mr["project_path"]
                iid = str(mr["iid"])
                nodes: list[tuple[dict, str]] = []
                try:
                    async for node in gql.stream(
                        GQL_MR_COMMITS,
                        connection_path=["project", "mergeRequest", "commitsWithoutMergeCommits"],
                        variables={"fullPath": pname, "iid": iid},
                        page_size=50,
                    ):
                        nodes.append((node, pname))
                except Exception as exc:
                    logger.warning("[commits/gql] Full fetch failed for %s!%s, using inline: %s", pname, iid, exc)
                    # Fallback: use the truncated inline data we already have
                    for node in mr.get("_commit_nodes") or []:
                        nodes.append((node, pname))
                return nodes

            # Fire all truncated MR fetches at the same time
            results = await asyncio.gather(*[_fetch_full(mr) for mr in truncated_mrs], return_exceptions=True)

            for result in results:
                if isinstance(result, Exception):
                    continue
                # pyrefly: ignore [not-iterable]
                for node, pname in result:
                    commit = _node_to_commit(node, pname)
                    if commit:
                        all_commits.append(commit)

    logger.info(
        "[commits/gql] %d commits — %d inline MRs (0 extra calls) + %d full-fetch MRs (%d concurrent calls)",
        len(all_commits),
        len(inline_mrs),
        len(truncated_mrs),
        len(truncated_mrs),
    )
    return all_commits, _commits_stats(all_commits)


async def get_user_commits_async(client, user, projects, since=None, until=None):
    """
    Async fetches commits for a user across given projects.
    """
    all_commits = []
    seen_shas = set()
    api_username, display_name, global_username, global_email, email_local = _resolve_identity(user)
    logger.info(
        "[commits] identity resolved: username=%s display_name=%s global_email=%s global_username=%s",
        api_username,
        display_name,
        global_email,
        global_username,
    )
    ist = timezone(timedelta(hours=5, minutes=30))

    stats = {
        "total": 0,
        "morning_commits": 0,
        "afternoon_commits": 0,
    }

    counters = {
        "projects_scanned": 0,
        "projects_with_hits": 0,
        "author_queries": 0,
        "fallback_queries": 0,
    }

    author_stages = _build_author_stages(user)
    stage_order_lock = threading.Lock()

    async def _fetch_project_commits(project):
        pid = project.get("id")
        pname = project.get("name_with_namespace")
        if not (global_email or global_username or display_name):
            return {"pid": pid, "commits": [], "count": 0, "error": None}

        pf_start = time.time()
        try:
            with stage_order_lock:
                ordered_stages = list(author_stages)

            for stage_name, author_terms in ordered_stages:
                try:
                    raw = await _fetch_project_commits_typed(client, pid, author_terms, since, until)
                except ProjectAccessError:
                    logger.debug("[commits] Project %s is inaccessible (403/404), skipping", pid)
                    return {"pid": pid, "commits": [], "count": 0, "error": None}
                counters["author_queries"] += len(author_terms)
                if stage_name == "fallback":
                    counters["fallback_queries"] += 1
                if raw:
                    if ordered_stages and ordered_stages[0][0] != stage_name:
                        with stage_order_lock:
                            live_names = [name for name, _terms in author_stages]
                            try:
                                current_index = live_names.index(stage_name)
                            except ValueError:
                                current_index = -1
                            if current_index > 0:
                                winning_stage = author_stages.pop(current_index)
                                author_stages.insert(0, winning_stage)
                    break

            commits_data = raw or []

            p_commits = []
            v_count = 0
            p_seen = set()

            for c in commits_data:
                sha = c.id
                if not sha or sha in p_seen:
                    continue

                c_author_name = (c.author_name or "").lower()
                c_author_email = (c.author_email or "").lower()

                if _is_commit_match(
                    api_username,
                    display_name,
                    global_username,
                    global_email,
                    email_local,
                    c_author_name,
                    c_author_email,
                ):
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
            pf_elapsed = time.time() - pf_start
            if v_count > 0:
                counters["projects_with_hits"] += 1
            if pf_elapsed > 5:
                logger.info("[commits] project %s (%s) took %.1fs", pid, pname, pf_elapsed)
            return {"pid": pid, "commits": p_commits, "count": v_count, "error": None}
        except Exception as e:
            return {"pid": pid, "commits": [], "count": 0, "error": str(e)}

    async def _projects():
        for p in projects:
            yield p

    fanout_start = time.time()
    results = []
    async for result in fanout(_projects(), _fetch_project_commits, concurrency=COMMIT_FETCH_CONCURRENCY):  # pyrefly: ignore [not-callable]
        results.append(result)
    fanout_elapsed = time.time() - fanout_start

    for res in results:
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

                slot = _slot_for_time(t_obj)
                if slot == "Morning":
                    stats["morning_commits"] += 1
                elif slot == "Afternoon":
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

    logger.info(
        "[commits] %s: projects=%d hits=%d queries=%d fallback=%d commits=%d time=%.2fs",
        user.get("username", "?"),
        counters["projects_scanned"],
        counters["projects_with_hits"],
        counters["author_queries"],
        counters["fallback_queries"],
        stats["total"],
        fanout_elapsed,
    )
    # pyrefly: ignore [bad-assignment]
    stats["fetch_time_seconds"] = round(fanout_elapsed, 2)

    return all_commits, stats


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

            @_commit_retry  # pyrefly: ignore [not-callable]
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
        @_commit_retry  # pyrefly: ignore [not-callable]
        async def _collect_all():
            results = []
            async for commit in gl.commits.stream_for_project(pid, **base_params):
                results.append(commit)
            return results

        return await _collect_all()
