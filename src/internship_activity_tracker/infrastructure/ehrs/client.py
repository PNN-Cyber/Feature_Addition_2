from __future__ import annotations

import logging
import os
import time
from datetime import date
from threading import Lock
from typing import Any

import dateutil.parser
import requests

logger = logging.getLogger(__name__)

DEFAULT_TIMEOUT = 15
_CACHE_TTL_SECONDS = 10 * 60
_CACHE_LOCK = Lock()
_CACHE: dict[str, tuple[float, dict[str, Any]]] = {}


def _cache_get(key: str) -> dict[str, Any] | None:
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


def _cache_set(key: str, value: dict[str, Any]) -> None:
    with _CACHE_LOCK:
        _CACHE[key] = (time.monotonic(), value)


def _as_list(payload: Any, keys: tuple[str, ...]) -> list[dict[str, Any]]:
    if isinstance(payload, list):
        return [item for item in payload if isinstance(item, dict)]
    if not isinstance(payload, dict):
        return []
    for key in keys:
        value = payload.get(key)
        if isinstance(value, list):
            return [item for item in value if isinstance(item, dict)]
    nested = payload.get("data")
    if isinstance(nested, list):
        return [item for item in nested if isinstance(item, dict)]
    if isinstance(nested, dict):
        return _as_list(nested, keys)
    return []


def _pick(source: dict[str, Any], *keys: str) -> Any:
    for key in keys:
        value = source.get(key)
        if value not in (None, ""):
            return value
    return None


def _date_only(value: Any) -> str:
    if isinstance(value, date):
        return value.isoformat()
    if not isinstance(value, str) or not value.strip():
        return ""
    raw = value.strip()
    try:
        return dateutil.parser.isoparse(raw).date().isoformat()
    except Exception:
        return raw[:10]


def _timestamp(value: Any) -> str:
    if value is None:
        return ""
    if isinstance(value, str):
        return value.strip().replace("Z", "+00:00")
    return str(value)


def _as_bool(value: Any) -> bool:
    if isinstance(value, bool):
        return value
    if isinstance(value, (int, float)):
        return value != 0
    if isinstance(value, str):
        return value.strip().lower() in {"1", "true", "yes", "y", "on"}
    return bool(value)


def _within_range(date_str: str, start_date: str | None, end_date: str | None) -> bool:
    if not date_str:
        return True
    if start_date and date_str < start_date:
        return False
    if end_date and date_str > end_date:
        return False
    return True


class EhrsClient:
    """Sync EHRS client for medical-camp volunteer evidence.

    This client intentionally normalizes only volunteer participation fields:
    signup, attendance, login/logout times, camp date/location, and badges.
    Patient, consultation, diagnosis, prescription, and other medical fields are
    neither requested explicitly nor returned by normalization helpers.
    """

    def __init__(self, base_url: str | None = None):
        self.base_url = (base_url or os.getenv("EHRS_BASE_URL", "https://ehrs.swecha.org")).rstrip("/")
        self.token: str | None = os.getenv("EHRS_TOKEN") or None

    def login(
        self,
        username: str | None = None,
        password: str | None = None,
        *,
        email: str | None = None,
    ) -> str:
        """Authenticate with EHRS using env/service-account credentials.

        EHRS auth was not confirmed in this tracker repo, so the client tries
        the common FastAPI shapes used by Swecha services: JSON username/email
        login and OAuth2 form login under the versioned auth route.
        """
        resolved_username = username or os.getenv("EHRS_USERNAME") or os.getenv("EHRS_EMAIL")
        resolved_email = email or os.getenv("EHRS_EMAIL") or resolved_username
        resolved_password = password or os.getenv("EHRS_PASSWORD")
        if not resolved_password or not (resolved_username or resolved_email):
            raise Exception("EHRS credentials are not configured.")

        attempts: list[tuple[str, dict[str, Any] | None, dict[str, Any] | None]] = []
        for path in ("/api/v1/auth/login", "/auth/login", "/api/v1/login", "/login"):
            url = f"{self.base_url}{path}"
            attempts.append((url, {"username": resolved_username, "password": resolved_password}, None))
            attempts.append((url, {"email": resolved_email, "password": resolved_password}, None))
            attempts.append(
                (url, None, {"username": resolved_username or resolved_email, "password": resolved_password})
            )

        last_error: Exception | None = None
        for url, json_payload, form_payload in attempts:
            try:
                response = requests.post(url, json=json_payload, data=form_payload, timeout=DEFAULT_TIMEOUT)
                if response.status_code in (404, 405, 422):
                    continue
                response.raise_for_status()
                data = response.json()
                if not isinstance(data, dict):
                    continue
                token = (
                    data.get("access_token")
                    or data.get("token")
                    or data.get("jwt")
                    or data.get("data", {}).get("access_token")
                )
                if token:
                    self.token = str(token)
                    return self.token
            except Exception as exc:
                last_error = exc
                continue
        raise Exception(f"EHRS login failed: {last_error or 'access token not found'}")

    def _headers(self) -> dict[str, str]:
        if not self.token:
            self.login()
        return {"Authorization": f"Bearer {self.token}", "Accept": "application/json"}

    def _get(self, path: str, *, params: dict[str, Any] | None = None) -> Any:
        url = f"{self.base_url}{path}"
        response = requests.get(url, headers=self._headers(), params=params, timeout=DEFAULT_TIMEOUT)
        response.raise_for_status()
        return response.json()

    def resolve_user_by_email(self, email: str) -> dict[str, Any] | None:
        normalized = email.strip().lower()
        if not normalized:
            return None
        cache_key = f"{self.base_url}|user|{normalized}"
        cached = _cache_get(cache_key)
        if cached is not None:
            return cached or None

        for path, params in (
            ("/api/v1/users", {"email": normalized}),
            ("/api/v1/users/search", {"email": normalized}),
            ("/users", {"email": normalized}),
            ("/users/search", {"email": normalized}),
        ):
            try:
                payload = self._get(path, params=params)
            except requests.HTTPError as exc:
                if exc.response is not None and exc.response.status_code == 404:
                    continue
                raise
            users = _as_list(payload, ("users", "results", "items"))
            if isinstance(payload, dict) and not users:
                users = [payload]
            for user in users:
                user_email = str(_pick(user, "email", "username", "login") or "").strip().lower()
                if user_email == normalized:
                    safe = {
                        "id": _pick(user, "id", "user_id", "uuid"),
                        "email": user_email,
                        "name": _pick(user, "name", "full_name", "username"),
                    }
                    _cache_set(cache_key, safe)
                    return safe
        _cache_set(cache_key, {})
        return None

    def fetch_camp(self, camp_id: Any) -> dict[str, Any]:
        if camp_id in (None, ""):
            return {}
        normalized = str(camp_id).strip()
        cache_key = f"{self.base_url}|camp|{normalized}"
        cached = _cache_get(cache_key)
        if cached is not None:
            return cached
        for path in (
            f"/api/v1/camps/{normalized}",
            f"/camps/{normalized}",
            f"/{normalized}",
        ):
            try:
                payload = self._get(path)
            except requests.HTTPError as exc:
                if exc.response is not None and exc.response.status_code == 404:
                    continue
                raise
            camp = (
                payload.get("data") if isinstance(payload, dict) and isinstance(payload.get("data"), dict) else payload
            )
            if isinstance(camp, dict):
                safe = {
                    "id": _pick(camp, "id", "camp_id"),
                    "camp_date": _date_only(_pick(camp, "camp_date", "date")),
                    "location": _pick(camp, "location"),
                }
                _cache_set(cache_key, safe)
                return safe
        _cache_set(cache_key, {})
        return {}

    def fetch_volunteer_activity(
        self,
        email: str,
        *,
        start_date: str | None = None,
        end_date: str | None = None,
    ) -> dict[str, Any]:
        normalized_email = email.strip().lower()
        if not normalized_email:
            return {"email": "", "user": None, "visits": [], "badges": [], "identity_warning": "missing_email"}
        cache_key = f"{self.base_url}|activity|{normalized_email}|{start_date or ''}|{end_date or ''}"
        cached = _cache_get(cache_key)
        if cached is not None:
            return cached

        user = self.resolve_user_by_email(normalized_email)
        raw_payloads: list[Any] = []
        query_candidates: list[tuple[str, dict[str, Any]]] = [
            ("/api/v1/volunteer/signup-status", {"email": normalized_email}),
            ("/volunteer/signup-status", {"email": normalized_email}),
        ]
        if user and user.get("id"):
            query_candidates.extend(
                [
                    ("/api/v1/volunteer/signup-status", {"user_id": user["id"]}),
                    ("/volunteer/signup-status", {"user_id": user["id"]}),
                ]
            )

        for path, params in query_candidates:
            try:
                raw_payloads.append(self._get(path, params=params))
                break
            except requests.HTTPError as exc:
                if exc.response is not None and exc.response.status_code in (400, 404, 422):
                    continue
                raise

        visits: list[dict[str, Any]] = []
        badges: list[dict[str, Any]] = []
        for payload in raw_payloads:
            visits.extend(self._normalize_visits(payload, start_date=start_date, end_date=end_date))
            badges.extend(self._normalize_badges(payload))

        result = {
            "email": normalized_email,
            "user": user,
            "visits": visits,
            "badges": badges,
            "identity_warning": None if user else "ehrs_account_not_resolved_by_email",
        }
        _cache_set(cache_key, result)
        return result

    def _normalize_visits(
        self,
        payload: Any,
        *,
        start_date: str | None,
        end_date: str | None,
    ) -> list[dict[str, Any]]:
        raw_visits = _as_list(payload, ("visits", "camp_visits", "campVisits", "signup_status", "data"))
        if isinstance(payload, dict) and not raw_visits and any(k in payload for k in ("camp_role", "attendance")):
            raw_visits = [payload]

        visits: list[dict[str, Any]] = []
        seen: set[tuple[Any, str, str]] = set()
        for item in raw_visits:
            role = str(_pick(item, "camp_role", "role") or "").strip().lower()
            if role and role != "volunteer":
                continue
            camp = item.get("camp") if isinstance(item.get("camp"), dict) else {}
            camp_id = _pick(item, "camp_id") or _pick(camp, "id", "camp_id")
            raw_camp_date = _pick(item, "camp_date", "date") or _pick(camp, "camp_date", "date")
            raw_location = _pick(item, "location") or _pick(camp, "location")
            if camp_id and (not raw_camp_date or not raw_location):
                camp = self.fetch_camp(camp_id)
                raw_camp_date = raw_camp_date or _pick(camp, "camp_date", "date")
                raw_location = raw_location or _pick(camp, "location")
            camp_date = _date_only(raw_camp_date)
            if not _within_range(camp_date, start_date, end_date):
                continue
            normalized = {
                "visit_id": _pick(item, "id", "visit_id", "camp_visit_id"),
                "camp_id": camp_id,
                "camp_date": camp_date,
                "location": raw_location,
                "camp_role": "volunteer",
                "signup": _as_bool(_pick(item, "signup", "signed_up", "is_signed_up")),
                "attendance": _as_bool(_pick(item, "attendance", "attended", "is_attended")),
                "login_time": _timestamp(_pick(item, "login_time", "loginTime", "check_in", "check_in_time")),
                "logout_time": _timestamp(_pick(item, "logout_time", "logoutTime", "check_out", "check_out_time")),
            }
            key = (normalized["visit_id"] or normalized["camp_id"], normalized["camp_date"], normalized["login_time"])
            if key in seen:
                continue
            seen.add(key)
            visits.append(normalized)
        return visits

    def _normalize_badges(self, payload: Any) -> list[dict[str, Any]]:
        raw_badges = _as_list(payload, ("badges", "user_badges", "userBadges", "recognitions"))
        badges: list[dict[str, Any]] = []
        seen: set[Any] = set()
        for item in raw_badges:
            badge = item.get("badge") if isinstance(item.get("badge"), dict) else item
            badge_id = _pick(item, "id", "user_badge_id") or _pick(badge, "id", "badge_id")
            if badge_id in seen:
                continue
            seen.add(badge_id)
            badges.append(
                {
                    "badge_id": badge_id,
                    "name": _pick(badge, "name", "title"),
                    "criteria_type": _pick(badge, "criteria_type", "criteriaType"),
                    "earned_at": _timestamp(_pick(item, "earned_at", "created_at", "awarded_at")),
                }
            )
        return badges
