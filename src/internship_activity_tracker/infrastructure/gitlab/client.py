import asyncio
import logging
import os
import random
import re
import time
from datetime import datetime, timezone
from typing import Any

import glabflow
import msgspec
from glabflow.graphql import GraphQLClient as GlabflowGraphQLClient
from glabflow.graphql.rest_cache import RestCache

from . import commits
from .bridge import get_global_loop, run_on_loop

# Set up logging
logger = logging.getLogger(__name__)


_ZERO_ROW: dict[str, Any] = {
    "Username": "",
    "Closed MRs": 0,
    "No Desc": 0,
    "No Issues": 0,
    "No Time Spent": 0,
    "No Unit Tests": 0,
    "Failed Pipeline": 0,
    "No Semantic Commits": 0,
    "No Internal Review": 0,
    "Merge > 1 Week": 0,
    "Merge > 2 Days": 0,
}

_ZERO_ISSUE_ROW: dict[str, Any] = {
    "Username": "",
    "Total Assigned": 0,
    "Opened Issues": 0,
    "Closed Issues": 0,
    "No Desc": 0,
    "No Labels": 0,
    "No Milestone": 0,
    "No Time Spent": 0,
    "Long Open Time (>2 days)": 0,
    "No Semantic Title": 0,
}

_JSON_DECODER = msgspec.json.Decoder()


class GitLabInstanceUnavailableException(RuntimeError):
    """Raised when GitLab is temporarily unavailable or rate-limiting requests."""

    def __init__(self, message: str, *, endpoint: str | None = None, attempts: int = 0, cause: Exception | None = None):
        super().__init__(message)
        self.endpoint = endpoint
        self.attempts = attempts
        self.cause = cause


def _decode_json(data) -> Any:
    """Decode JSON bytes or already-parsed data from glabflow."""
    if isinstance(data, (dict, list)):
        return data
    if isinstance(data, (bytes, bytearray)):
        try:
            return _JSON_DECODER.decode(data)
        except Exception:
            return []
    return data if data is not None else []


class GitLabClient:
    def __init__(self, base_url: str, token: str, is_oauth: bool = False):
        self.base_url = base_url.rstrip("/")
        self.api_base = f"{self.base_url}/api/v4"
        self.token = token
        self.is_oauth = is_oauth
        self.error_msg = None
        self._gl: glabflow.Client | None = None
        self._gql_gl: glabflow.Client | None = None
        self._gql: GlabflowGraphQLClient | None = None
        self._sem: asyncio.Semaphore | None = None
        self._rest_init_lock = asyncio.Lock()
        self._graphql_init_lock = asyncio.Lock()
        self._rest_init_error: str | None = None
        self._graphql_init_error: str | None = None
        self._last_rest_init_total_seconds = 0.0
        self._last_graphql_init_total_seconds = 0.0
        self._rest_cache: RestCache = RestCache(max_size=500, default_ttl=1800)
        self._gql_rest_cache: RestCache = RestCache(max_size=500, default_ttl=1800)
        self._retry_max_attempts = 3
        self._retry_initial_delay = 0.5
        self._retry_max_delay = 5.0
        self._circuit_open = False
        self._circuit_opened_at = 0.0
        self._circuit_failure_count = 0
        self._circuit_reset_timeout = 10.0
        commits.register_rest_cache(self._rest_cache)

        # All operations are now bridged to a single, persistent global loop.
        self._loop = get_global_loop()

    def _run_sync(self, coro, timeout=60):
        """Bridge sync call to the background global event loop."""
        return run_on_loop(coro, timeout=timeout)

    async def _ensure_rest_client(self) -> glabflow.Client:
        gl = self._gl
        if gl is not None and self._sem is not None:
            return gl

        async with self._rest_init_lock:
            gl = self._gl
            if gl is not None and self._sem is not None:
                return gl
            if self._rest_init_error:
                raise RuntimeError(self._rest_init_error)

            logger.info("GitLabClient REST init start base_url=%s oauth=%s", self.base_url, self.is_oauth)
            try:
                started_at = time.monotonic()
                ssl_verify = os.environ.get("GITLAB_SSL_VERIFY", "True").lower() in ("true", "1", "t")
                gl = glabflow.Client(
                    base_url=self.api_base,
                    token=self.token,
                    auth_type="bearer" if self.is_oauth else "token",
                    concurrency=25,
                    timeout=30.0,
                    ssl=ssl_verify,
                    cache=self._rest_cache,
                    safe_mode=True,
                    adaptive_concurrency=True,
                )
                await gl.__aenter__()
                self._gl = gl
                self._sem = asyncio.Semaphore(25)
                self._last_rest_init_total_seconds = time.monotonic() - started_at
                logger.info(
                    "GitLabClient REST init complete base_url=%s total=%.2fs",
                    self.base_url,
                    self._last_rest_init_total_seconds,
                )
                return gl
            except Exception as e:
                self._rest_init_error = str(e) or type(e).__name__
                self.error_msg = self._rest_init_error
                logger.error("GitLabClient REST init failed base_url=%s error=%s", self.base_url, self._rest_init_error)
                raise RuntimeError(f"GitLab REST client initialization failed: {self._rest_init_error}") from e

    async def _ensure_graphql_client(self) -> GlabflowGraphQLClient:
        gql = self._gql
        if gql is not None:
            return gql

        wait_started_at = time.monotonic()
        async with self._graphql_init_lock:
            lock_wait = time.monotonic() - wait_started_at
            gql = self._gql
            if gql is not None:
                if lock_wait > 0.01:
                    logger.info(
                        "GitLabClient GraphQL init reused after lock wait base_url=%s wait=%.2fs",
                        self.base_url,
                        lock_wait,
                    )
                return gql
            if self._graphql_init_error:
                raise RuntimeError(self._graphql_init_error)

            logger.info("GitLabClient GraphQL init start base_url=%s oauth=%s", self.base_url, self.is_oauth)
            try:
                started_at = time.monotonic()
                ssl_verify = os.environ.get("GITLAB_SSL_VERIFY", "True").lower() in ("true", "1", "t")
                construct_started_at = time.monotonic()
                gql_gl = glabflow.Client(
                    base_url=self.base_url,
                    token=self.token,
                    auth_type="bearer" if self.is_oauth else "token",
                    concurrency=25,
                    timeout=30.0,
                    ssl=ssl_verify,
                    cache=self._gql_rest_cache,
                    safe_mode=True,
                    adaptive_concurrency=True,
                )
                construct_elapsed = time.monotonic() - construct_started_at
                enter_started_at = time.monotonic()
                await gql_gl.__aenter__()
                enter_elapsed = time.monotonic() - enter_started_at
                self._gql_gl = gql_gl
                gql = GlabflowGraphQLClient(gql_gl)
                gql.configure_cache(enabled=True, ttl=600, max_size=1000)
                gql.configure_retry(max_attempts=3, base_delay=0.5, max_delay=5.0, exponential_base=2)
                gql.configure_rate_limiting(enabled=True, min_delay=0.05, max_delay=1.0)
                gql.configure_tracing(enabled=False)
                gql.configure_complexity(max_score=10000)
                self._gql = gql
                self._last_graphql_init_total_seconds = time.monotonic() - started_at
                logger.info(
                    "GitLabClient GraphQL init complete base_url=%s wait=%.2fs construct=%.2fs enter=%.2fs total=%.2fs",
                    self.base_url,
                    lock_wait,
                    construct_elapsed,
                    enter_elapsed,
                    self._last_graphql_init_total_seconds,
                )
                return gql
            except Exception as e:
                self._graphql_init_error = str(e) or type(e).__name__
                self.error_msg = self._graphql_init_error
                logger.error(
                    "GitLabClient GraphQL init failed base_url=%s wait=%.2fs error=%s",
                    self.base_url,
                    lock_wait,
                    self._graphql_init_error,
                )
                raise RuntimeError(f"GitLab GraphQL client initialization failed: {self._graphql_init_error}") from e

    @property
    def client(self):
        """Returns the glabflow Client instance (for compatibility)."""
        return self._gl

    @property
    def gql(self) -> GlabflowGraphQLClient | None:
        """Returns the GraphQL client instance."""
        return self._gql

    async def _sleep(self, delay: float) -> None:
        await asyncio.sleep(delay)

    def _retry_delay(self, attempt: int) -> float:
        base_delay = min(self._retry_initial_delay * (2 ** (attempt - 1)), self._retry_max_delay)
        jitter = random.uniform(0.0, 0.25 * base_delay)
        return base_delay + jitter

    def _should_retry(self, exc: Exception) -> bool:
        if isinstance(exc, (asyncio.TimeoutError, TimeoutError, ConnectionError, OSError)):
            return True
        if isinstance(exc, (glabflow.RateLimitError, glabflow.TransientError, glabflow.ServerError)):
            return True

        status_code = None
        for attr in ("status_code", "status", "code"):
            value = getattr(exc, attr, None)
            if isinstance(value, int):
                status_code = value
                break

        if status_code is None:
            response = getattr(exc, "response", None)
            if response is not None:
                status_code = getattr(response, "status_code", None)

        if isinstance(status_code, int):
            return status_code in {429, 500, 502, 503, 504}

        message = str(exc).lower()
        return any(
            token in message for token in ("429", "too many requests", "rate limit", "timed out", "connection reset")
        )

    def _circuit_breaker_open(self) -> bool:
        if not self._circuit_open:
            return False
        if time.monotonic() - self._circuit_opened_at >= self._circuit_reset_timeout:
            self._circuit_open = False
            self._circuit_failure_count = 0
            return False
        return True

    def _record_success(self) -> None:
        self._circuit_failure_count = 0
        self._circuit_open = False

    def _record_failure(self) -> None:
        self._circuit_failure_count += 1
        if self._circuit_failure_count >= 3:
            self._circuit_open = True
            self._circuit_opened_at = time.monotonic()

    async def _execute_with_retry(self, request_fn, *, endpoint: str) -> Any:
        if self._circuit_breaker_open():
            raise GitLabInstanceUnavailableException(
                f"GitLab circuit is open for {endpoint}; backing off before retrying.",
                endpoint=endpoint,
                attempts=self._retry_max_attempts,
            )

        last_exc: Exception | None = None
        for attempt in range(1, self._retry_max_attempts + 1):
            try:
                result = await request_fn()
                self._record_success()
                return result
            except glabflow.NotFoundError:
                self._record_success()
                raise
            except Exception as exc:
                last_exc = exc
                self._record_failure()
                if not self._should_retry(exc) or attempt >= self._retry_max_attempts:
                    raise GitLabInstanceUnavailableException(
                        f"GitLab request failed for {endpoint}: {exc}",
                        endpoint=endpoint,
                        attempts=attempt,
                        cause=exc,
                    ) from exc

                delay = self._retry_delay(attempt)
                logger.warning(
                    "GitLab request failed for %s attempt=%d/%d error=%s retrying_in=%.2fs",
                    endpoint,
                    attempt,
                    self._retry_max_attempts,
                    exc,
                    delay,
                )
                await self._sleep(delay)

        if last_exc is not None:
            raise GitLabInstanceUnavailableException(
                f"GitLab request failed for {endpoint}: {last_exc}",
                endpoint=endpoint,
                attempts=self._retry_max_attempts,
                cause=last_exc,
            ) from last_exc
        raise GitLabInstanceUnavailableException(f"GitLab request failed for {endpoint}", endpoint=endpoint)

    async def _async_get(self, endpoint: str, params: dict | None = None, request_timeout: float | None = None) -> Any:
        """Single GET request via glabflow. Returns decoded JSON."""
        gl = await self._ensure_rest_client()

        path = endpoint if endpoint.startswith("/") else f"/{endpoint}"
        if path.startswith("/api/v4"):
            path = path[len("/api/v4") :]

        # Robust handling of parameters via query string to avoid serialization issues
        if params:
            from urllib.parse import urlencode

            query = urlencode({k: v for k, v in params.items() if v is not None})
            connector = "&" if "?" in path else "?"
            path = f"{path}{connector}{query}"

        sem = self._sem
        if sem is None:
            sem = asyncio.Semaphore(25)
            self._sem = sem

        async def _call() -> Any:
            request_path = path
            async with sem:
                return await asyncio.create_task(gl.get(request_path, request_timeout=request_timeout))

        try:
            return _decode_json(await self._execute_with_retry(_call, endpoint=path))
        except glabflow.NotFoundError:
            return []
        except GitLabInstanceUnavailableException:
            raise
        except Exception as e:
            logger.error(f"GET {path} failed: {type(e).__name__} - {e}")
            raise GitLabInstanceUnavailableException(
                f"GitLab request failed for {path}: {e}", endpoint=path, cause=e
            ) from e

    async def _async_request(self, method, endpoint, params=None):
        """Full HTTP request dispatcher (GET/POST/PUT/DELETE)."""
        gl = await self._ensure_rest_client()
        sem = self._sem
        if sem is None:
            sem = asyncio.Semaphore(25)
            self._sem = sem

        path = endpoint if endpoint.startswith("/") else f"/{endpoint}"
        if path.startswith("/api/v4"):
            path = path[len("/api/v4") :]

        async def _call() -> Any:
            request_path = path
            async with sem:
                if method.upper() == "GET":
                    if params:
                        from urllib.parse import urlencode

                        query = urlencode({k: v for k, v in params.items() if v is not None})
                        connector = "&" if "?" in request_path else "?"
                        request_path = f"{request_path}{connector}{query}"
                    return await asyncio.create_task(gl.get(request_path))
                if method.upper() == "POST":
                    return await asyncio.create_task(gl.post(request_path, **(params or {})))
                return await asyncio.create_task(gl.get(request_path))

        try:
            return _decode_json(await self._execute_with_retry(_call, endpoint=path))
        except glabflow.NotFoundError:
            return []
        except GitLabInstanceUnavailableException:
            raise
        except Exception as e:
            logger.error(f"{method} {path} failed: {type(e).__name__} - {e}")
            raise GitLabInstanceUnavailableException(
                f"GitLab request failed for {path}: {e}", endpoint=path, cause=e
            ) from e

    async def _async_get_paginated(self, endpoint, params=None, per_page=100, max_pages=10):
        """Paginated GET using glabflow's paginate() async generator."""
        gl = await self._ensure_rest_client()

        path = endpoint if endpoint.startswith("/") else f"/{endpoint}"
        if path.startswith("/api/v4"):
            path = path[len("/api/v4") :]

        all_items: list = []
        p_params = {**(params or {}), "per_page": per_page}

        async def _call_paginated() -> list:
            page_count = 0
            all_pages: list = []
            async for raw_page in gl.paginate(path, ordered=False, **p_params):
                page_count += 1
                page_data = _decode_json(raw_page)
                if isinstance(page_data, list):
                    all_pages.extend(page_data)
                elif isinstance(page_data, dict):
                    all_pages.append(page_data)

                if page_count >= max_pages:
                    break
            return all_pages

        try:
            return await self._execute_with_retry(_call_paginated, endpoint=path)
        except GitLabInstanceUnavailableException:
            raise
        except Exception as e:
            logger.error(f"Paginated GET {path} failed: {type(e).__name__} - {e}")
            raise GitLabInstanceUnavailableException(
                f"GitLab request failed for {path}: {e}", endpoint=path, cause=e
            ) from e

        return all_items

    async def _evaluate_single_mr(self, mr: dict) -> tuple[str, dict]:
        uname = mr.get("_username", "unknown")
        pid, iid = mr.get("project_id"), mr.get("iid")
        flags = {
            "is_terminal": mr.get("state") in ("merged", "closed"),
            "is_merged": mr.get("state") == "merged",
            "is_closed_rejected": mr.get("state") == "closed",
            "no_desc": False,
            "no_issues": False,
            "no_time": False,
            "no_unit_tests": False,
            "failed_pipe": False,
            "no_semantic_commits": False,
            "no_internal_review": True,
            "merge_gt_2_days": False,
            "merge_gt_1_week": False,
        }

        try:
            desc = mr.get("description") or ""
            if not str(desc).strip():
                flags["no_desc"] = True

            # 1. Pipeline Check — use inline GraphQL data if available, else REST
            pipeline = mr.get("head_pipeline") or mr.get("pipeline")
            if pipeline and isinstance(pipeline, dict):
                if pipeline.get("status") == "failed":
                    flags["failed_pipe"] = True
            elif flags["is_closed_rejected"]:
                pl = await self._async_request("GET", f"/projects/{pid}/merge_requests/{iid}/pipelines")
                if pl and isinstance(pl, list) and len(pl) > 0:
                    if pl[0].get("status") == "failed":
                        flags["failed_pipe"] = True

            # 2. Time Spent Check — GraphQL pre-populates time_stats correctly
            ts = mr.get("time_stats")
            if ts is None or (isinstance(ts, dict) and not ts):
                # pyrefly: ignore [missing-attribute]
                ts = await self._gl.mrs.get_time_stats(pid, iid)

            if isinstance(ts, dict) and ts.get("total_time_spent", 0) == 0:
                flags["no_time"] = True

            # 3. Semantic Commits Check — use inline GraphQL commit titles if available
            inline_commit_msgs: list[str] = mr.get("_commit_msgs") or []
            if inline_commit_msgs:
                has_any_semantic = any(
                    re.match(
                        r"^(feat|fix|chore|docs|style|refactor|perf|test|build|ci|revert)(\(.*?\))?!?:",
                        msg.lower(),
                    )
                    for msg in inline_commit_msgs
                )
                flags["no_semantic_commits"] = not has_any_semantic
            else:
                commit_msgs: list[str] = []
                project_path = mr.get("project_path")
                if project_path:
                    try:
                        gql_client = await self._ensure_graphql_client()
                        from glabflow.graphql import get_merge_request_commits

                        q = get_merge_request_commits()
                        data = await gql_client.execute(
                            str(q),
                            {"fullPath": project_path, "iid": str(iid), "after": None, "first": 100},
                        )
                        conn = (data.get("project") or {}).get("mergeRequest") or {}
                        nodes = (conn.get("commitsWithoutMergeCommits") or {}).get("nodes") or []
                        commit_msgs = [c.get("title", "") or "" for c in nodes]
                    except Exception:
                        pass
                if not commit_msgs:
                    try:
                        # pyrefly: ignore [missing-attribute]
                        m_commits = await self._gl.mrs.list_commits(pid, iid)
                        if m_commits and isinstance(m_commits, list):
                            commit_msgs = [
                                str(c.get("message", "") if isinstance(c, dict) else getattr(c, "message", "")).lower()
                                for c in m_commits
                            ]
                    except Exception:
                        pass
                if commit_msgs:
                    has_any_semantic = any(
                        re.match(
                            r"^(feat|fix|chore|docs|style|refactor|perf|test|build|ci|revert)(\(.*?\))?!?:",
                            msg.lower(),
                        )
                        for msg in commit_msgs
                    )
                    flags["no_semantic_commits"] = not has_any_semantic
                else:
                    title_lower = str(mr.get("title") or "").lower()
                    if not re.match(
                        r"^(feat|fix|chore|docs|style|refactor|perf|test|build|ci|revert)(\(.*?\))?!?:", title_lower
                    ):
                        flags["no_semantic_commits"] = True

            # 4. Internal Review — skip REST when upvotes or note count already tells us
            upvotes = mr.get("upvotes", 0)
            user_notes_count = mr.get("user_notes_count", -1)
            m_notes: list | None = None
            if upvotes > 0:
                # Has upvotes → confirmed human engagement
                flags["no_internal_review"] = False
            elif user_notes_count == 0:
                # Zero notes, zero upvotes → no review possible
                flags["no_internal_review"] = True
            else:
                m_notes = await self._async_request("GET", f"/projects/{pid}/merge_requests/{iid}/notes")
                mr_author_id = mr.get("author", {}).get("id")
                has_human_review = any(
                    not n.get("system") and n.get("author", {}).get("id") != mr_author_id for n in (m_notes or [])
                )
                flags["no_internal_review"] = not has_human_review

            # 5. Issues check
            content = f"{mr.get('title', '')} {mr.get('description', '')}"
            if re.search(r"#\d+|issue\s*#?\d+|\[\d+\]", content, re.IGNORECASE):
                flags["no_issues"] = False
            else:
                iss = await self._async_request("GET", f"/projects/{pid}/merge_requests/{iid}/issues")
                if not iss:
                    has_issue_link_in_notes = any(
                        re.search(r"#\d+|issue\s*#?\d+|\[\d+\]", n.get("body", ""), re.IGNORECASE)
                        for n in (m_notes or [])
                    )
                    if not has_issue_link_in_notes:
                        flags["no_issues"] = True

            # 6. Unit Tests check — use inline GraphQL commit titles if available
            title_l = str(mr.get("title") or "").lower()
            if "test" in title_l or "spec" in title_l:
                flags["no_unit_tests"] = False
            elif inline_commit_msgs:
                h_tests = any("test" in msg.lower() or "spec" in msg.lower() for msg in inline_commit_msgs)
                flags["no_unit_tests"] = not h_tests
            else:
                chg = await self._async_request("GET", f"/projects/{pid}/merge_requests/{iid}/changes")
                h_tests = any(
                    "test" in str(c.get("new_path", "")).lower() or "spec" in str(c.get("new_path", "")).lower()
                    for c in (chg.get("changes", []) if isinstance(chg, dict) else [])
                )
                flags["no_unit_tests"] = not h_tests

            created_s = mr.get("created_at")
            merged_s = mr.get("merged_at")
            if created_s:
                created_dt = datetime.strptime(created_s[:19], "%Y-%m-%dT%H:%M:%S").replace(tzinfo=timezone.utc)
                end_dt = (
                    datetime.strptime(merged_s[:19], "%Y-%m-%dT%H:%M:%S").replace(tzinfo=timezone.utc)
                    if merged_s
                    else (
                        datetime.strptime(mr.get("closed_at", "")[:19], "%Y-%m-%dT%H:%M:%S").replace(
                            tzinfo=timezone.utc
                        )
                        if mr.get("state") == "closed" and mr.get("closed_at")
                        else datetime.now(timezone.utc)
                    )
                )
                diff = (end_dt - created_dt).total_seconds() / 86400
                if diff > 2:
                    flags["merge_gt_2_days"] = True
                if diff > 7:
                    flags["merge_gt_1_week"] = True
        except Exception:
            pass
        return uname, flags

    async def _evaluate_single_issue(self, issue: dict) -> tuple[str, dict]:
        """Evaluate a single issue for quality metrics."""
        uname = issue.get("_username", "unknown")
        flags = {
            "is_opened": issue.get("state") == "opened",
            "is_closed": issue.get("state") == "closed",
            "no_desc": False,
            "no_labels": False,
            "no_milestone": False,
            "no_time": False,
            "long_open_time": False,
            "no_semantic_title": False,
        }

        try:
            # 1. Description Check
            desc = issue.get("description") or ""
            if not str(desc).strip():
                flags["no_desc"] = True

            # 2. Labels Check
            labels = issue.get("labels") or []
            if not labels or len(labels) == 0:
                flags["no_labels"] = True

            # 3. Milestone Check
            milestone = issue.get("milestone")
            if not milestone:
                flags["no_milestone"] = True

            # 4. Time Spent Check
            ts = issue.get("time_stats")
            if ts is None or (isinstance(ts, dict) and not ts):
                try:
                    pid = issue.get("project_id")
                    iid = issue.get("iid")
                    if pid and iid:
                        ts = await self._async_request("GET", f"/projects/{pid}/issues/{iid}/time_stats")
                except Exception:
                    ts = {}

            if isinstance(ts, dict) and ts.get("total_time_spent", 0) == 0:
                flags["no_time"] = True

            # 5. Semantic Title Check
            title_lower = str(issue.get("title") or "").lower()
            semantic_prefixes = ("feat", "fix", "docs", "style", "refactor", "perf", "test", "chore", "bug")
            if not any(title_lower.startswith(p) for p in semantic_prefixes):
                flags["no_semantic_title"] = True

            # 6. Long Open Time Check (issues open for more than 2 days)
            created_s = issue.get("created_at")
            closed_s = issue.get("closed_at")
            if created_s:
                created_dt = datetime.strptime(created_s[:19], "%Y-%m-%dT%H:%M:%S").replace(tzinfo=timezone.utc)
                end_dt = (
                    datetime.strptime(closed_s[:19], "%Y-%m-%dT%H:%M:%S").replace(tzinfo=timezone.utc)
                    if closed_s
                    else datetime.now(timezone.utc)
                )
                diff = (end_dt - created_dt).total_seconds() / 86400
                if diff > 2:
                    flags["long_open_time"] = True

        except Exception:
            pass

        return uname, flags

    def _evaluate_single_mr_efficiently(self, mr: dict) -> tuple[str, dict]:
        """
        Evaluate a single MR for quality metrics using ONLY data already present in the list response.
        ZERO additional API calls.
        """
        uname = mr.get("_username", "unknown")

        flags = {
            "is_merged": mr.get("state") == "merged",
            "is_closed": mr.get("state") == "closed",
            "is_terminal": mr.get("state") in ("merged", "closed"),
            "no_desc": False,
            "no_issues": False,
            "no_time": False,
            "failed_pipe": False,
            "no_semantic_commits": False,
            "no_internal_review": False,
            "merge_gt_2_days": False,
            "merge_gt_1_week": False,
        }

        try:
            # 1. Description Check
            desc = mr.get("description") or ""
            if not str(desc).strip():
                flags["no_desc"] = True

            # 2. Pipeline Check (head_pipeline is often in list response)
            pipeline = mr.get("head_pipeline") or mr.get("pipeline")
            if pipeline and isinstance(pipeline, dict):
                if pipeline.get("status") == "failed":
                    flags["failed_pipe"] = True

            # 3. Time Spent Check (Only if present in list response)
            if "time_stats" in mr:
                ts = mr.get("time_stats", {})
                if isinstance(ts, dict) and ts.get("total_time_spent", 0) == 0:
                    flags["no_time"] = True
            else:
                flags["no_time"] = False

            # 4. Semantic commits — use inline GraphQL commit messages when available
            inline_commit_msgs: list[str] = mr.get("_commit_msgs") or []
            if inline_commit_msgs:
                has_any_semantic = any(
                    re.match(
                        r"^(feat|fix|chore|docs|style|refactor|perf|test|build|ci|revert)(\(.*?\))?!?:",
                        msg.lower(),
                    )
                    for msg in inline_commit_msgs
                )
                flags["no_semantic_commits"] = not has_any_semantic
            else:
                title_lower = str(mr.get("title") or "").lower()
                if not re.match(
                    r"^(feat|fix|chore|docs|style|refactor|perf|test|build|ci|revert)(\(.*?\))?!?:", title_lower
                ):
                    flags["no_semantic_commits"] = True

            # 5. Internal Review (Heuristic: upvotes or notes)
            upvotes = mr.get("upvotes", 0)
            notes_count = mr.get("user_notes_count", 0)
            if upvotes == 0 and notes_count == 0:
                flags["no_internal_review"] = True

            # 6. Issues check (Heuristic: search description/title)
            content = f"{mr.get('title', '')} {desc}"
            if not re.search(r"#\d+|issue\s*#?\d+|\[\d+\]", content, re.IGNORECASE):
                flags["no_issues"] = True

            # 7. Merge Duration
            created_s = mr.get("created_at")
            merged_s = mr.get("merged_at") or mr.get("closed_at")
            if created_s and merged_s:
                created_dt = datetime.strptime(created_s[:19], "%Y-%m-%dT%H:%M:%S").replace(tzinfo=timezone.utc)
                end_dt = datetime.strptime(merged_s[:19], "%Y-%m-%dT%H:%M:%S").replace(tzinfo=timezone.utc)
                diff = (end_dt - created_dt).total_seconds() / 86400
                if diff > 2:
                    flags["merge_gt_2_days"] = True
                if diff > 7:
                    flags["merge_gt_1_week"] = True
        except Exception:
            pass
        return uname, flags

    def _evaluate_single_issue_efficiently(self, issue: dict) -> tuple[str, dict]:
        """
        Evaluate a single issue for quality metrics using ONLY data already present in the list response.
        ZERO additional API calls.
        """
        uname = issue.get("_username", "unknown")
        flags = {
            "is_opened": issue.get("state") == "opened",
            "is_closed": issue.get("state") == "closed",
            "no_desc": False,
            "no_labels": False,
            "no_milestone": False,
            "no_time": False,
            "long_open_time": False,
            "no_semantic_title": False,
        }

        try:
            # 1. Description Check
            desc = issue.get("description") or ""
            if not str(desc).strip():
                flags["no_desc"] = True

            # 2. Labels Check
            labels = issue.get("labels") or []
            if not labels:
                flags["no_labels"] = True

            # 3. Milestone Check
            if not issue.get("milestone"):
                flags["no_milestone"] = True

            # 4. Time Spent Check (Only if present)
            if "time_stats" in issue:
                ts = issue.get("time_stats", {})
                if isinstance(ts, dict) and ts.get("total_time_spent", 0) == 0:
                    flags["no_time"] = True
            else:
                flags["no_time"] = False

            # 5. Semantic Title Check
            title_lower = str(issue.get("title") or "").lower()
            semantic_prefixes = ("feat", "fix", "docs", "style", "refactor", "perf", "test", "chore", "bug")
            if not any(title_lower.startswith(p) for p in semantic_prefixes):
                flags["no_semantic_title"] = True

            # 6. Long Open Time Check (> 2 days)
            created_s = issue.get("created_at")
            closed_s = issue.get("closed_at")
            if created_s:
                created_dt = datetime.strptime(created_s[:19], "%Y-%m-%dT%H:%M:%S").replace(tzinfo=timezone.utc)
                end_dt = (
                    datetime.strptime(closed_s[:19], "%Y-%m-%dT%H:%M:%S").replace(tzinfo=timezone.utc)
                    if closed_s
                    else datetime.now(timezone.utc)
                )
                diff = (end_dt - created_dt).total_seconds() / 86400
                if diff > 2:
                    flags["long_open_time"] = True

        except Exception:
            pass
        return uname, flags

    def batch_evaluate_mrs_efficiently(self, mrs: list[dict]) -> dict[str, Any]:
        """
        Evaluate a list of MRs efficiently.
        Returns aggregated stats for a single user.
        """
        stats = {
            "Closed MRs": 0,
            "No Desc": 0,
            "No Issues": 0,
            "No Time Spent": 0,
            "Failed Pipeline": 0,
            "No Semantic Commits": 0,
            "No Internal Review": 0,
            "Merge > 1 Week": 0,
            "Merge > 2 Days": 0,
        }

        closed_mrs = [mr for mr in mrs if mr.get("state") in ("merged", "closed")]

        for mr in closed_mrs:
            _, f = self._evaluate_single_mr_efficiently(mr)
            stats["Closed MRs"] += 1
            if f.get("no_desc"):
                stats["No Desc"] += 1
            if f.get("no_issues"):
                stats["No Issues"] += 1
            if f.get("no_time"):
                stats["No Time Spent"] += 1
            if f.get("failed_pipe"):
                stats["Failed Pipeline"] += 1
            if f.get("no_semantic_commits"):
                stats["No Semantic Commits"] += 1
            if f.get("no_internal_review"):
                stats["No Internal Review"] += 1
            if f.get("merge_gt_1_week"):
                stats["Merge > 1 Week"] += 1
            if f.get("merge_gt_2_days"):
                stats["Merge > 2 Days"] += 1

        return stats

    def batch_evaluate_issues_efficiently(self, issues: list[dict]) -> dict[str, Any]:
        """
        Evaluate a list of Issues efficiently.
        Returns aggregated stats for a single user.
        """
        stats = {
            "Total Assigned": len(issues),
            "Opened Issues": len([i for i in issues if i.get("state") == "opened"]),
            "Closed Issues": 0,
            "No Desc": 0,
            "No Labels": 0,
            "No Milestone": 0,
            "No Time Spent": 0,
            "Long Open Time (>2 days)": 0,
            "No Semantic Title": 0,
        }

        closed_issues = [i for i in issues if i.get("state") == "closed"]

        for issue in closed_issues:
            _, f = self._evaluate_single_issue_efficiently(issue)
            stats["Closed Issues"] += 1
            if f.get("no_desc"):
                stats["No Desc"] += 1
            if f.get("no_labels"):
                stats["No Labels"] += 1
            if f.get("no_milestone"):
                stats["No Milestone"] += 1
            if f.get("no_time"):
                stats["No Time Spent"] += 1
            if f.get("long_open_time"):
                stats["Long Open Time (>2 days)"] += 1
            if f.get("no_semantic_title"):
                stats["No Semantic Title"] += 1

        return stats

    def _request(self, method, endpoint, params=None):
        return self._run_sync(self._async_request(method, endpoint, params))

    def _get(self, endpoint, params=None, request_timeout: float | None = None):
        return self._run_sync(self._async_get(endpoint, params=params, request_timeout=request_timeout))

    def _get_paginated(self, endpoint, params=None, per_page=100, max_pages=10):
        return self._run_sync(self._async_get_paginated(endpoint, params, per_page, max_pages))

    async def _shutdown(self) -> None:
        gql_gl = self._gql_gl
        if gql_gl is not None:
            await gql_gl.__aexit__(None, None, None)
        gl = self._gl
        if gl is not None:
            await gl.__aexit__(None, None, None)

    def close(self):
        """Exit the GitLab client context gracefully."""
        if self._gql is None and self._gl is None:
            return
        try:
            logger.info("GitLabClient cleanup start base_url=%s", self.base_url)
            run_on_loop(self._shutdown(), timeout=15)
            logger.info("GitLabClient cleanup complete base_url=%s", self.base_url)
        except Exception as e:
            logger.error("GitLabClient cleanup failed base_url=%s error=%s", self.base_url, e)
        finally:
            self._gql = None
            self._gql_gl = None
            self._gl = None
            self._sem = None
            self._rest_init_error = None
            self._graphql_init_error = None
