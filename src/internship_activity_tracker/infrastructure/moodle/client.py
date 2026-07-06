"""Sync client for learning.swecha.org (Moodle), mirroring infrastructure/corpus/client.py's
shape: plain requests calls, module-level TTL cache, no async bridge — Moodle's web-service
REST API is a single synchronous, token-authenticated endpoint dispatched by function name.
"""

import logging
import os
import time
from threading import Lock
from typing import Any

import requests

logger = logging.getLogger(__name__)

DEFAULT_TIMEOUT = 15
_CACHE_TTL_SECONDS = 10 * 60
_CACHE_LOCK = Lock()
_CACHE: dict[str, tuple[float, Any]] = {}


def _cache_get(key: str) -> Any | None:
    now = time.monotonic()
    with _CACHE_LOCK:
        entry = _CACHE.get(key)
        if entry is None:
            return None
        stored_at, value = entry
        if now - stored_at > _CACHE_TTL_SECONDS:
            _CACHE.pop(key, None)
            return None
        return value


def _cache_set(key: str, value: Any) -> None:
    with _CACHE_LOCK:
        _CACHE[key] = (time.monotonic(), value)


def _flatten_params(params: dict[str, Any]) -> dict[str, Any]:
    """Moodle's REST API expects list params as ``key[0]=..., key[1]=...``."""
    flat: dict[str, Any] = {}
    for key, value in params.items():
        if isinstance(value, list):
            for i, item in enumerate(value):
                flat[f"{key}[{i}]"] = item
        else:
            flat[key] = value
    return flat


class MoodleClient:
    def __init__(self, base_url: str | None = None, service_shortname: str | None = None):
        resolved_base_url = base_url or os.getenv("MOODLE_BASE_URL", "https://learning.swecha.org")
        self.base_url = resolved_base_url.rstrip("/")
        self.service_shortname = service_shortname or os.getenv("MOODLE_SERVICE_SHORTNAME", "")
        self.token: str | None = None

    def login(self, username: str, password: str) -> str:
        """Authenticate with Moodle and store the resulting web-service token.

        API Endpoint: POST /login/token.php
        """
        url = f"{self.base_url}/login/token.php"
        payload = {"username": username, "password": password, "service": self.service_shortname}
        response = requests.post(url, data=payload, timeout=DEFAULT_TIMEOUT)
        response.raise_for_status()

        data = response.json()
        token = data.get("token")
        if not token:
            raise Exception(data.get("error") or "Moodle login failed: token not found in response.")

        self.token = token
        return token

    def _call(self, wsfunction: str, *, cache: bool = True, **params: Any) -> Any:
        """Call a Moodle web-service function.

        Every wsfunction is dispatched through the same endpoint
        (``/webservice/rest/server.php``) rather than per-resource paths.
        """
        if not self.token:
            raise Exception("Authentication required. Please login first.")

        cache_key = ""
        if cache:
            cache_key = "|".join([self.base_url, wsfunction, repr(sorted(params.items()))])
            cached = _cache_get(cache_key)
            if cached is not None:
                logger.debug("[Moodle] cache hit wsfunction=%s", wsfunction)
                return cached

        url = f"{self.base_url}/webservice/rest/server.php"
        request_params = _flatten_params(params)
        request_params.update({"wstoken": self.token, "wsfunction": wsfunction, "moodlewsrestformat": "json"})

        logger.debug("[Moodle] GET %s wsfunction=%s params=%s", url, wsfunction, params)
        response = requests.get(url, params=request_params, timeout=DEFAULT_TIMEOUT)
        response.raise_for_status()

        data = response.json()
        # Moodle returns 200 OK with an error envelope on failure rather than a non-2xx status.
        if isinstance(data, dict) and data.get("exception"):
            raise Exception(f"Moodle error ({data.get('errorcode')}): {data.get('message')}")

        if cache:
            _cache_set(cache_key, data)
        return data

    def get_user_by_email(self, email: str) -> dict[str, Any] | None:
        """Resolve a Moodle user by email via core_user_get_users_by_field."""
        results = self._call("core_user_get_users_by_field", field="email", values=[email])
        if isinstance(results, list) and results:
            return results[0]
        return None

    def get_enrolled_courses(self, userid: int) -> list[dict[str, Any]]:
        """Enrolled courses + lastaccess via core_enrol_get_users_courses."""
        result = self._call("core_enrol_get_users_courses", userid=userid)
        return result if isinstance(result, list) else []

    def get_course_completion_status(self, courseid: int, userid: int) -> dict[str, Any]:
        """Overall course completion via core_completion_get_course_completion_status."""
        result = self._call("core_completion_get_course_completion_status", courseid=courseid, userid=userid)
        return result if isinstance(result, dict) else {}

    def get_activities_completion_status(self, courseid: int, userid: int) -> dict[str, Any]:
        """Per-activity completion via core_completion_get_activities_completion_status."""
        result = self._call("core_completion_get_activities_completion_status", courseid=courseid, userid=userid)
        return result if isinstance(result, dict) else {}

    def get_grade_items(self, courseid: int, userid: int) -> dict[str, Any]:
        """Assignment/quiz grades via gradereport_user_get_grade_items."""
        result = self._call("gradereport_user_get_grade_items", courseid=courseid, userid=userid)
        return result if isinstance(result, dict) else {}
