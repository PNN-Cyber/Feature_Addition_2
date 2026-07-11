import asyncio
import logging
import os
import time
from typing import Any

import glabflow
import msgspec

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


class GitLabInstanceUnavailableError(RuntimeError):
    """Raised when GitLab is temporarily unavailable or rate-limiting requests."""

    def __init__(self, message: str, *, endpoint: str | None = None, attempts: int = 0, cause: Exception | None = None):
        super().__init__(message)
        self.endpoint = endpoint
        self.attempts = attempts
        self.cause = cause


class GitLabClient:
    def __init__(self, token: str | None = None, url: str | None = None):
        self.url = url or os.getenv("GITLAB_URL", "https://code.swecha.org")
        self.token = token or os.getenv("GITLAB_TOKEN")
        # Initialize internal client instances
        self._client = glabflow.AsyncClient(endpoint=self.url, token=self.token)
        
        # Circuit Breaker state
        self._failure_count = 0
        self._last_failure_time = 0.0
        self._circuit_breaker_threshold = 5
        self._circuit_breaker_timeout = 30.0  # seconds
        self._retry_max_attempts = 3

    def _circuit_breaker_open(self) -> bool:
        """Checks if the circuit breaker is open (blocking incoming requests)."""
        if self._failure_count >= self._circuit_breaker_threshold:
            current_time = time.time()
            if current_time - self._last_failure_time < self._circuit_breaker_timeout:
                return True
            # Timeout expired, reset to half-open state
            self._failure_count = 0
        return False

    def _record_failure(self):
        """Increments failure count and sets the timestamp."""
        self._failure_count += 1
        self._last_failure_time = time.time()

    def _should_retry(self, exc: Exception) -> bool:
        """Determines if the type of failure warrants an exponential backoff retry."""
        # Retry on status 429 or server errors (5xx)
        if hasattr(exc, "status_code"):
            return exc.status_code == 429 or exc.status_code >= 500
        return True

    async def _execute_with_retry(self, request_fn, *, endpoint: str) -> Any:
        """Executes a network request function with a circuit breaker wrapper."""
        if self._circuit_breaker_open():
            raise GitLabInstanceUnavailableError(
                f"GitLab circuit is open for {endpoint}; backing off before retrying.",
                endpoint=endpoint,
            )

        attempt = 0
        last_exc = None
        
        while attempt < self._retry_max_attempts:
            attempt += 1
            try:
                return await request_fn()
            except Exception as exc:
                last_exc = exc
                self._record_failure()
                
                if not self._should_retry(exc) or attempt >= self._retry_max_attempts:
                    raise GitLabInstanceUnavailableError(
                        f"GitLab request failed for {endpoint}: {exc}",
                        endpoint=endpoint,
                        cause=exc,
                    ) from exc
                
                sleep_time = (2 ** attempt) + (time.time() % 1)
                logger.warning(f"Request failed. Retrying in {sleep_time:.2f}s (Attempt {attempt}/{self._retry_max_attempts})...")
                await asyncio.sleep(sleep_time)

        if last_exc is not None:
            raise GitLabInstanceUnavailableError(
                f"GitLab request failed for {endpoint}: {last_exc}",
                endpoint=endpoint,
                cause=last_exc,
            ) from last_exc
            
        raise GitLabInstanceUnavailableError(f"GitLab request failed for {endpoint}", endpoint=endpoint)

    async def _async_get(self, endpoint: str, params: dict | None = None, request_timeout: float | None = None) -> Any:
        """Performs a standard asynchronous GET request wrapper."""
        path = endpoint
        try:
            async def _call_get():
                return await self._client.get(endpoint, params=params, timeout=request_timeout)
            
            return await self._execute_with_retry(_call_get, endpoint=path)
        except glabflow.NotFoundError:
            return []
        except GitLabInstanceUnavailableError:
            raise
        except Exception as e:
            logger.error(f"GET {path} failed: {type(e).__name__} - {e}")
            raise GitLabInstanceUnavailableError(
                f"GitLab request failed for {path}: {e}", endpoint=path, cause=e
            ) from e

    async def _async_request(self, method: str, endpoint: str, data: dict | None = None) -> Any:
        """Performs custom operational requests (POST, PUT, PATCH, DELETE)."""
        path = endpoint
        try:
            async def _call_custom():
                return await self._client.request(method, endpoint, json=data)
            
            return await self._execute_with_retry(_call_custom, endpoint=path)
        except glabflow.NotFoundError:
            return []
        except GitLabInstanceUnavailableError:
            raise
        except Exception as e:
            logger.error(f"{method} {path} failed: {type(e).__name__} - {e}")
            raise GitLabInstanceUnavailableError(
                f"GitLab request failed for {path}: {e}", endpoint=path, cause=e
            ) from e

    async def _async_get_paginated(self, endpoint: str, params: dict | None = None) -> list[Any]:
        """Fetches all items over multi-page navigation indexes smoothly."""
        path = endpoint
        try:
            async def _call_paginated():
                return await self._client.get_paginated(endpoint, params=params)
            return await self._execute_with_retry(_call_paginated, endpoint=path)
        except GitLabInstanceUnavailableError:
            raise
        except Exception as e:
            logger.error(f"Paginated GET {path} failed: {type(e).__name__} - {e}")
            raise GitLabInstanceUnavailableError(
                f"GitLab request failed for {path}: {e}", endpoint=path, cause=e
            ) from e