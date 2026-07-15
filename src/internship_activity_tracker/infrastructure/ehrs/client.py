"""Sync client for api.ehrs.swecha.org (Swecha Medical Camp Platform), mirroring
infrastructure/corpus/client.py and infrastructure/moodle/client.py's shape:
plain requests calls, module-level TTL cache, no async bridge.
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


class EHRSClient:
    def __init__(self, base_url: str | None = None):
        resolved_base_url = base_url or os.getenv("EHRS_BASE_URL", "https://api.ehrs.swecha.org")
        self.base_url = resolved_base_url.rstrip("/")
        self.token: str | None = None

    def login(self, phone_number: str, password: str) -> str:
        """Authenticate with EHRS API using phone number and password.

        API Endpoint: POST /api/v1/auth/login
        Request Body: { "phone_number": "...", "password": "..." }
        Response: { "access_token": "...", "token_type": "bearer" }
        """
        url = f"{self.base_url}/api/v1/auth/login"
        payload = {"phone_number": phone_number, "password": password}
        response = requests.post(url, json=payload, timeout=DEFAULT_TIMEOUT)
        response.raise_for_status()

        data = response.json()
        token = data.get("access_token")
        if not token:
            raise Exception("EHRS login failed: access token not found in response.")

        self.token = token
        return token

    def _call(self, endpoint: str, method: str = "GET", *, cache: bool = True, **params: Any) -> Any:
        """Helper to invoke authenticated endpoints with cache support."""
        if not self.token:
            raise Exception("Authentication required. Please login first.")

        cache_key = ""
        if cache and method == "GET":
            cache_key = "|".join([self.base_url, endpoint, repr(sorted(params.items()))])
            cached = _cache_get(cache_key)
            if cached is not None:
                logger.debug("[EHRS] cache hit endpoint=%s", endpoint)
                return cached

        url = f"{self.base_url}{endpoint}"
        headers = {"Authorization": f"Bearer {self.token}"}

        logger.debug("[EHRS] %s %s params=%s", method, url, params)
        if method == "GET":
            response = requests.get(url, headers=headers, params=params, timeout=DEFAULT_TIMEOUT)
        else:
            response = requests.request(method, url, headers=headers, json=params, timeout=DEFAULT_TIMEOUT)

        response.raise_for_status()
        data = response.json()

        if cache and method == "GET":
            _cache_set(cache_key, data)
        return data

    def get_volunteer_profile(self) -> dict[str, Any]:
        """Fetch volunteer profile data (including badges).

        API Endpoint: GET /api/v1/volunteers/me
        """
        result = self._call("/api/v1/volunteers/me")
        return result if isinstance(result, dict) else {}

    def get_volunteer_camps(self) -> list[dict[str, Any]]:
        """Fetch camps / attendance logs for the volunteer.

        API Endpoint: GET /api/v1/volunteers/me/camps
        """
        result = self._call("/api/v1/volunteers/me/camps")
        return result if isinstance(result, list) else []
