import json
import logging
import os
import re
import time
from threading import Lock
from typing import Any

import requests

logger = logging.getLogger(__name__)

UUID_PATTERN = re.compile(r"^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$", re.IGNORECASE)
DEFAULT_TIMEOUT = 15
_UUID_CACHE: dict[str, str] = {}
_UUID_CACHE_LOCK = Lock()
_CATEGORY_CACHE_TTL_SECONDS = 15 * 60
_LANGUAGE_CACHE_TTL_SECONDS = 15 * 60
_CONTRIBUTIONS_CACHE_TTL_SECONDS = 10 * 60
_RECORDS_CACHE_TTL_SECONDS = 10 * 60
_SHARED_CACHE_LOCK = Lock()
_CATEGORY_CACHE: dict[str, tuple[float, list[dict[str, Any]]]] = {}
_LANGUAGE_CACHE: dict[str, tuple[float, list[dict[str, Any]]]] = {}
_CONTRIBUTIONS_CACHE: dict[str, tuple[float, list[dict[str, Any]]]] = {}
_RECORDS_CACHE: dict[str, tuple[float, list[dict[str, Any]]]] = {}


def _cache_get(
    cache: dict[str, tuple[float, list[dict[str, Any]]]],
    key: str,
    ttl_seconds: int,
) -> list[dict[str, Any]] | None:
    now = time.monotonic()
    with _SHARED_CACHE_LOCK:
        entry = cache.get(key)
        if entry is None:
            return None
        stored_at, value = entry
        if now - stored_at > ttl_seconds:
            cache.pop(key, None)
            return None
        return value


def _cache_set(
    cache: dict[str, tuple[float, list[dict[str, Any]]]],
    key: str,
    value: list[dict[str, Any]],
) -> None:
    with _SHARED_CACHE_LOCK:
        cache[key] = (time.monotonic(), value)


def _pick_string(source: dict[str, Any], keys: tuple[str, ...]) -> str | None:
    for key in keys:
        value = source.get(key)
        if isinstance(value, str) and value.strip():
            return value.strip()
        if isinstance(value, (int, float)):
            return str(value)
    return None


def _parse_timestamp(source: dict[str, Any]) -> str | None:
    for key in (
        "timestamp",
        "uploaded_at",
        "uploadedAt",
        "created_at",
        "createdAt",
        "submitted_at",
        "submittedAt",
        "recorded_at",
        "recordedAt",
        "date",
        "datetime",
    ):
        raw = source.get(key)
        if not raw:
            continue
        if isinstance(raw, (int, float)):
            try:
                from datetime import datetime, timezone

                return datetime.fromtimestamp(float(raw), tz=timezone.utc).isoformat()
            except Exception:
                continue
        if isinstance(raw, str) and raw.strip():
            return raw.strip().replace("Z", "+00:00")
    return None


def _unique_non_empty_strings(values: list[str]) -> list[str]:
    seen: set[str] = set()
    results: list[str] = []
    for value in values:
        candidate = value.strip()
        if not candidate or candidate in seen:
            continue
        seen.add(candidate)
        results.append(candidate)
    return results


def _parse_text_values(value: Any, depth: int = 0) -> list[str]:
    if depth > 6 or value is None:
        return []
    if isinstance(value, str):
        return [value.strip()] if value.strip() else []
    if isinstance(value, list):
        vals: list[str] = []
        for entry in value:
            vals.extend(_parse_text_values(entry, depth + 1))
        return _unique_non_empty_strings(vals)
    if isinstance(value, dict):
        for key in ("name", "slug", "title", "value", "label"):
            vals = _parse_text_values(value.get(key), depth + 1)
            if vals:
                return vals
    return []


class CorpusClient:
    def __init__(self, base_url: str | None = None):
        resolved_base_url = base_url or os.getenv("CORPUS_BASE_URL", "https://api.corpus.swecha.org")
        self.base_url = resolved_base_url.rstrip("/")
        self.token: str | None = None

    def login(self, phone: str, password: str) -> str:
        """Authenticate with Corpus API using phone/password.

        Args:
            phone: Phone number (e.g., "+1234567890")
            password: Password

        Returns:
            JWT access token string

        Raises:
            Exception if login fails

        API Endpoint: POST /api/v1/auth/login
        Request Body: { "phone": "...", "password": "..." }
        Response: { "access_token": "..." }
        """
        url = f"{self.base_url}/api/v1/auth/login"
        payload = {"phone": phone, "password": password}
        response = requests.post(url, json=payload, timeout=DEFAULT_TIMEOUT)
        response.raise_for_status()

        data = response.json()
        token: str = data.get("access_token", "")
        if not token:
            raise Exception("Login failed: Access token not found in response.")

        self.token = token
        return token

    def _resolve_user_to_uuid(self, user_identifier: str) -> str:
        """Resolve a username to UUID if necessary.

        The /users/{user_identifier} endpoint accepts either username or UUID.
        The /records/ endpoint requires a UUID for user_id.

        Args:
            user_identifier: Either a username or UUID

        Returns:
            The user's UUID

        Raises:
            Exception if user not found or token missing
        """
        t0 = time.monotonic()
        if not self.token:
            raise Exception("Authentication required. Please login first.")

        if UUID_PATTERN.match(user_identifier):
            return user_identifier

        cache_key = f"{self.base_url}|{user_identifier.strip().lower()}"
        with _UUID_CACHE_LOCK:
            cached_uuid = _UUID_CACHE.get(cache_key)
        if cached_uuid:
            logger.debug("[Corpus] UUID cache hit user=%s", user_identifier)
            return cached_uuid

        url = f"{self.base_url}/api/v1/users/{user_identifier}"
        headers = {"Authorization": f"Bearer {self.token}"}
        logger.debug(f"[Corpus] Resolving user '{user_identifier}' to UUID via {url}")
        response = requests.get(url, headers=headers, timeout=DEFAULT_TIMEOUT)
        response.raise_for_status()

        user_data = response.json()
        user_id: str = user_data.get("id", "")
        logger.debug(f"[Corpus] User '{user_identifier}' resolved to UUID: {user_id}")
        if not user_id:
            raise Exception(f"Could not resolve user '{user_identifier}' to UUID")
        with _UUID_CACHE_LOCK:
            _UUID_CACHE[cache_key] = user_id
        logger.debug("[Corpus] Resolved user=%s uuid_time=%.2fs", user_identifier, time.monotonic() - t0)
        return user_id

    def fetch_records(
        self,
        user_id: str,
        start_date: str | None = None,
        end_date: str | None = None,
    ) -> list[dict[str, Any]]:
        """Fetch Corpus records for a user, optionally filtered by date range.

        Args:
            user_id: Corpus user ID (or username)
            start_date: Start date in YYYY-MM-DD format (optional, filters client-side)
            end_date: End date in YYYY-MM-DD format (optional, filters client-side)

        Returns:
            List of record dicts containing standup entries

        API Endpoint: GET /api/v1/records/
        Query Params: user_id, media_type, skip, limit
        Headers: Authorization: Bearer {token}
        Note: date filtering is done client-side via published_date field
        """
        if not self.token:
            raise Exception("Authentication required. Please login first.")

        t0 = time.monotonic()
        normalized_user_id = user_id.strip()
        uuid_user_id = self._resolve_user_to_uuid(normalized_user_id)
        cache_key = "|".join(
            [
                self.base_url,
                uuid_user_id,
                start_date or "",
                end_date or "",
            ]
        )
        cached_records = _cache_get(_RECORDS_CACHE, cache_key, _RECORDS_CACHE_TTL_SECONDS)
        if cached_records is not None:
            logger.debug(
                "[Corpus] Records cache hit user=%s total=%d start=%s end=%s",
                normalized_user_id,
                len(cached_records),
                start_date,
                end_date,
            )
            return list(cached_records)
        logger.debug(
            f"[Corpus] Fetching records for user_id={uuid_user_id}, start_date={start_date}, end_date={end_date}"
        )

        all_records: list[dict[str, Any]] = []
        skip = 0
        limit = 100

        while True:
            url = f"{self.base_url}/api/v1/records/"
            params: dict[str, Any] = {"user_id": uuid_user_id, "skip": skip, "limit": limit}
            headers = {"Authorization": f"Bearer {self.token}"}

            logger.debug(f"[Corpus] GET {url} params={params}")
            response = requests.get(url, params=params, headers=headers, timeout=DEFAULT_TIMEOUT)
            response.raise_for_status()

            data = response.json()
            if isinstance(data, dict):
                records = data.get("records", [])
            else:
                records = data if isinstance(data, list) else []
            logger.debug(f"[Corpus] Fetched {len(records)} records (skip={skip}, limit={limit})")
            if not records:
                break
            all_records.extend(records)
            if len(records) < limit:
                break
            skip += limit

        logger.debug(f"[Corpus] Total records fetched: {len(all_records)}")
        if all_records:
            sample = all_records[0]
            logger.debug(f"[Corpus] Sample record keys: {list(sample.keys())}")
            logger.debug(f"[Corpus] Sample record: {sample}")

        if start_date or end_date:
            filtered: list[dict[str, Any]] = []
            for record in all_records:
                # Defensive check: ensure record belongs to the requested user
                rec_user_id = record.get("user_id")
                if rec_user_id and rec_user_id != uuid_user_id:
                    logger.warning(
                        f"[Corpus] Skipping record {record.get('id')} - user_id mismatch: {rec_user_id} != {uuid_user_id}"
                    )
                    continue

                published = record.get("published_date", "")
                if not isinstance(published, str) or not published:
                    created_at = record.get("created_at", "")
                    published = created_at[:10] if isinstance(created_at, str) and created_at else ""

                # Normalise to date-only (YYYY-MM-DD) so datetime strings like
                # "2026-06-19T20:00:00" don't accidentally fail the end_date comparison.
                published_date_only = (
                    published[:10] if isinstance(published, str) and len(published) >= 10 else published
                )

                if isinstance(published_date_only, str) and published_date_only:
                    if start_date and published_date_only < start_date:
                        continue
                    if end_date and published_date_only > end_date:
                        continue
                filtered.append(record)
            logger.debug(
                f"[Corpus] Date filtering: {len(all_records)} -> {len(filtered)} records (start={start_date}, end={end_date})"
            )
            logger.debug(
                "[Corpus] Records user=%s total=%d filtered=%d fetch_time=%.2fs",
                user_id,
                len(all_records),
                len(filtered),
                time.monotonic() - t0,
            )
            _cache_set(_RECORDS_CACHE, cache_key, list(filtered))
            return filtered

        logger.debug(
            "[Corpus] Records user=%s total=%d fetch_time=%.2fs",
            user_id,
            len(all_records),
            time.monotonic() - t0,
        )
        _cache_set(_RECORDS_CACHE, cache_key, list(all_records))
        return all_records

    def fetch_user_contributions(
        self,
        user_identifier: str,
        media_type: str = "audio",
    ) -> list[dict[str, Any]]:
        """Fetch contributions for a user filtered by media type.

        Hits ``/api/v1/users/{user_identifier}/contributions/{media_type}`` which
        returns a ``ContributionFilterRead`` payload (items under a ``contributions``
        key), with fallback for legacy list/dict variants.

        Args:
            user_identifier: Corpus username or UUID
            media_type: Media type filter (``audio``, ``video``, ``text``,
                ``image``, ``document``).  Defaults to ``audio``.

        Returns:
            List of raw contribution dicts from the Corpus server.
        """
        if not self.token:
            raise Exception("Authentication required. Please login first.")

        normalized_user = user_identifier.strip().lower()
        normalized_media = media_type.strip().lower()
        cache_key = f"{self.base_url}|{normalized_user}|{normalized_media}"
        cached = _cache_get(_CONTRIBUTIONS_CACHE, cache_key, _CONTRIBUTIONS_CACHE_TTL_SECONDS)
        if cached is not None:
            logger.debug(
                "[Corpus] Contributions (%s) cache hit user=%s count=%d",
                normalized_media,
                user_identifier,
                len(cached),
            )
            return list(cached)

        url = f"{self.base_url}/api/v1/users/{user_identifier}/contributions/{normalized_media}"
        headers = {"Authorization": f"Bearer {self.token}"}
        logger.info("[Corpus] GET %s", url)
        response = requests.get(url, headers=headers, timeout=DEFAULT_TIMEOUT)
        if response.status_code == 404:
            logger.info(
                "[Corpus] Contributions (%s) user=%s count=0 status=404",
                normalized_media,
                user_identifier,
            )
            _cache_set(_CONTRIBUTIONS_CACHE, cache_key, [])
            return []
        response.raise_for_status()

        data = response.json()
        contributions: list[dict[str, Any]] = []

        raw = data.get("contributions") if isinstance(data, dict) else data
        if isinstance(raw, list):
            contributions = [item for item in raw if isinstance(item, dict)]
        elif isinstance(raw, dict):
            for candidate in (
                raw.get(k) for k in ("items", "results", "records", "contributions", "data", normalized_media)
            ):
                if isinstance(candidate, list):
                    contributions = [item for item in candidate if isinstance(item, dict)]
                    break
        elif isinstance(data, list):
            contributions = [item for item in data if isinstance(item, dict)]

        _cache_set(_CONTRIBUTIONS_CACHE, cache_key, list(contributions))
        logger.info(
            "[Corpus] Contributions (%s) user=%s count=%d",
            normalized_media,
            user_identifier,
            len(contributions),
        )
        return contributions

    @staticmethod
    def normalize_contribution(
        item: dict[str, Any],
        index: int,
        *,
        uploader_username: str | None = None,
    ) -> dict[str, Any]:
        """Normalize a raw ``ContributionResponse`` item into internal standup-audio shape.

        Unlike legacy ``/records/`` payloads, ``ContributionResponse`` items carry
        ``category_ids`` (list of UUIDs) and ``record_tags`` (list of strings) instead
        of inline ``category``/``tag`` scalars.  This helper maps both shapes to the
        normalized dictionary expected by the standup service.
        """
        record_id = str(item.get("id") or item.get("_id") or item.get("record_id") or item.get("uuid") or "")
        if not record_id:
            record_id = f"audio-{index + 1}"

        category_ids: list[str] = [str(cid) for cid in (item.get("category_ids") or []) if cid]
        inline_categories: list[str] = [str(v) for v in _parse_text_values(item.get("category")) if v] + [
            str(v) for v in _parse_text_values(item.get("categories")) if v
        ]
        all_categories = category_ids + inline_categories

        tag_ids: list[str] = [str(t) for t in (item.get("record_tags") or item.get("tags") or []) if t]
        inline_tags: list[str] = [str(v) for v in _parse_text_values(item.get("tag")) if v]
        all_tags = tag_ids + inline_tags

        labels = _unique_non_empty_strings(all_categories + all_tags)

        uploaded_at = _parse_timestamp(item)
        audio_url = _pick_string(
            item, ("audio_url", "file_url", "record_url", "url", "audioUrl", "fileUrl", "recordUrl")
        )

        tagged_usernames = [u.strip().lower() for u in (item.get("tagged_usernames") or []) if u and str(u).strip()]

        normalized_uploader = (
            (uploader_username or "").strip().lower()
            or _pick_string(item, ("username", "corpus_username", "user_username", "creator"))
            or ""
        )

        return {
            "id": record_id,
            "category": all_categories[0] if all_categories else "",
            "tag": all_tags[0] if all_tags else "",
            "labels": labels,
            "uploaded_at": uploaded_at,
            "audio_url": audio_url or "",
            "tagged_usernames": _unique_non_empty_strings(tagged_usernames),
            "uploader_username": normalized_uploader,
        }

    def fetch_categories(self) -> list[dict[str, Any]]:
        """Fetch available Corpus categories."""
        if not self.token:
            raise Exception("Authentication required. Please login first.")

        cache_key = self.base_url
        cached = _cache_get(_CATEGORY_CACHE, cache_key, _CATEGORY_CACHE_TTL_SECONDS)
        if cached is not None:
            logger.debug("[Corpus] Categories cache hit count=%d", len(cached))
            return list(cached)

        url = f"{self.base_url}/api/v1/categories/"
        headers = {"Authorization": f"Bearer {self.token}"}
        logger.info("[Corpus] GET %s", url)
        response = requests.get(url, headers=headers, timeout=DEFAULT_TIMEOUT)
        response.raise_for_status()

        data = response.json()
        if not isinstance(data, list):
            return []

        categories = [item for item in data if isinstance(item, dict)]
        _cache_set(_CATEGORY_CACHE, cache_key, list(categories))
        return categories

    def fetch_languages(self) -> list[dict[str, Any]]:
        """Fetch the Corpus language registry."""
        if not self.token:
            raise Exception("Authentication required. Please login first.")

        cache_key = self.base_url
        cached = _cache_get(_LANGUAGE_CACHE, cache_key, _LANGUAGE_CACHE_TTL_SECONDS)
        if cached is not None:
            logger.debug("[Corpus] Languages cache hit count=%d", len(cached))
            return list(cached)

        url = f"{self.base_url}/api/v1/languages"
        headers = {"Authorization": f"Bearer {self.token}"}
        logger.info("[Corpus] GET %s", url)
        response = requests.get(url, headers=headers, timeout=DEFAULT_TIMEOUT)
        response.raise_for_status()

        data = response.json()
        if not isinstance(data, list):
            raise Exception("Corpus languages response must be a list.")

        languages = [item for item in data if isinstance(item, dict)]
        _cache_set(_LANGUAGE_CACHE, cache_key, list(languages))
        return languages

    def get_me(self, token: str | None = None) -> dict[str, Any]:
        """Fetch the currently authenticated user's Corpus profile.

        Args:
            token: JWT access token.  Falls back to self.token if not provided.

        Returns:
            Dict with profile fields, e.g.:
            {
              "id": "...",
              "username": "...",
              "email": "...",
              "full_name": "...",
              "institution_id": "...",
              "institution_name": "...",
              ...
            }

        API Endpoint: GET /api/v1/auth/me
        Headers: Authorization: Bearer {token}
        """
        t = token or self.token
        if not t:
            raise Exception("Authentication required. Please login first.")

        url = f"{self.base_url}/api/v1/auth/me"
        headers = {"Authorization": f"Bearer {t}"}
        logger.debug(f"[Corpus] GET {url}")
        response = requests.get(url, headers=headers)
        response.raise_for_status()
        data: dict[str, Any] = response.json()
        logger.debug(f"[Corpus] /me response keys: {list(data.keys())}")
        return data

    def get_institution(self, institution_id: str) -> dict[str, Any] | None:
        """Fetch a single institution's details.

        API Endpoint: GET /api/v1/institutions/{id}

        Returns:
            The raw institution dict, or None if Corpus has no such institution.
        """
        if not self.token:
            raise Exception("Authentication required. Please login first.")

        url = f"{self.base_url}/api/v1/institutions/{institution_id}"
        headers = {"Authorization": f"Bearer {self.token}"}
        logger.debug(f"[Corpus] GET {url}")
        response = requests.get(url, headers=headers, timeout=DEFAULT_TIMEOUT)
        if response.status_code == 404:
            return None
        response.raise_for_status()

        data = response.json()
        return data if isinstance(data, dict) else None

    def fetch_record_url(self, record_id: str) -> str | None:
        """Resolve a playable URL for a Corpus record."""
        if not self.token:
            raise Exception("Authentication required. Please login first.")

        url = f"{self.base_url}/api/v1/records/{record_id}/record-url"
        headers = {"Authorization": f"Bearer {self.token}"}
        logger.debug(f"[Corpus] GET {url}")
        response = requests.get(url, headers=headers)
        if response.status_code == 404:
            return None
        response.raise_for_status()

        data = response.json()
        if not isinstance(data, dict):
            return None

        nested = data.get("data") if isinstance(data.get("data"), dict) else {}
        return (
            data.get("url")
            or data.get("record_url")
            or data.get("file_url")
            or data.get("audio_url")
            or nested.get("url")
            or nested.get("record_url")
            or nested.get("file_url")
            or nested.get("audio_url")
        )

    def _headers(self, token: str | None = None, accept: str = "application/json") -> dict[str, str]:
        resolved_token = token or self.token
        if not resolved_token:
            raise Exception("Authentication required. Please login first.")
        return {
            "Authorization": f"Bearer {resolved_token}",
            "Accept": accept,
        }

    def suggest_tags(self, query: str, limit: int = 10) -> dict[str, Any]:
        url = f"{self.base_url}/api/v1/records/tags/suggest"
        headers = self._headers()
        params = {"query": query, "limit": limit}
        logger.info("[Corpus] GET %s", url)
        response = requests.get(url, params=params, headers=headers)
        response.raise_for_status()
        data = response.json()
        return data if isinstance(data, dict) else {}

    def resolve_standup_category_ids(self) -> dict[str, str]:
        """Resolve Internship and Stand-Up category names to their Corpus IDs.

        Returns:
            Dict mapping canonical name ("Internship", "Stand-Up") to category ID.

        Raises:
            Exception if either category cannot be resolved.
        """
        categories = self.fetch_categories()
        result: dict[str, str] = {}

        def _norm(value: str) -> str:
            return re.sub(r"[^a-z0-9]", "", value.strip().lower())

        target_keys = {_norm("Internship"): "Internship", _norm("Standup"): "Stand-Up", _norm("Stand-Up"): "Stand-Up"}

        for cat in categories:
            cat_id: str | None = cat.get("id")
            if not cat_id:
                continue
            for field in ("name", "title"):
                val = cat.get(field)
                if val:
                    normalized = _norm(str(val))
                    canon = target_keys.get(normalized)
                    if canon and canon not in result:
                        result[canon] = cat_id

        for name in ("Internship", "Stand-Up"):
            if name not in result:
                raise Exception(f"Could not resolve category '{name}' from Corpus categories")

        return result

    def verify_location(self, latitude: float, longitude: float) -> dict[str, Any]:
        url = f"{self.base_url}/api/v1/location/verify-location"
        headers = self._headers()
        logger.info("[Corpus] POST %s", url)
        response = requests.post(url, json={"latitude": latitude, "longitude": longitude}, headers=headers)
        response.raise_for_status()
        data = response.json()
        return data if isinstance(data, dict) else {}

    def upload_chunk(
        self,
        *,
        chunk_bytes: bytes,
        chunk_filename: str,
        filename: str,
        chunk_index: int,
        total_chunks: int,
        upload_uuid: str,
    ) -> dict[str, Any]:
        url = f"{self.base_url}/api/v1/records/upload/chunk"
        headers = self._headers(accept="application/json")
        headers.pop("Accept", None)
        logger.info("[Corpus] POST %s", url)
        files = {
            "chunk": (chunk_filename, chunk_bytes),
        }
        data = {
            "filename": filename,
            "chunk_index": str(chunk_index),
            "total_chunks": str(total_chunks),
            "upload_uuid": upload_uuid,
        }
        response = requests.post(url, headers=headers, data=data, files=files)
        response.raise_for_status()
        payload = response.json()
        return payload if isinstance(payload, dict) else {}

    def finalize_upload(self, form_fields: dict[str, Any]) -> dict[str, Any]:
        url = f"{self.base_url}/api/v1/records/upload"
        headers = self._headers(accept="application/json")
        headers.pop("Accept", None)
        logger.info("[Corpus] POST %s", url)
        serialized_fields: dict[str, str] = {}
        for key, value in form_fields.items():
            if value is None:
                continue
            if isinstance(value, list):
                serialized_fields[key] = json.dumps([str(item) for item in value])
            elif isinstance(value, dict):
                serialized_fields[key] = json.dumps(value)
            else:
                serialized_fields[key] = str(value)
        response = requests.post(url, headers=headers, data=serialized_fields)
        response.raise_for_status()
        payload = response.json()
        return payload if isinstance(payload, dict) else {}

    def extract_audio_urls(self, records: list[dict[str, Any]]) -> list[str]:
        """Extract audio file URLs from Corpus records.

        Args:
            records: List of record dicts from fetch_records

        Returns:
            List of audio file URLs where media_type is "audio" (or all file_urls if no media_type specified)
        """
        logger.debug(f"[Corpus] extract_audio_urls called with {len(records)} records")
        audio_urls = [
            record["file_url"]
            for record in records
            if record.get("file_url") and (record.get("media_type") is None or record.get("media_type") == "audio")
        ]
        logger.debug(f"[Corpus] Extracted {len(audio_urls)} audio URLs")
        for i, url in enumerate(audio_urls):
            logger.debug(f"[Corpus] Audio URL {i + 1}: {url}")
        return audio_urls

    def extract_all_media(self, records: list[dict[str, Any]]) -> dict[str, list[dict[str, Any]]]:
        """Extract and classify all media files from Corpus records by type.

        Classifies each record into one of four buckets: audio, image, video, file.
        Classification is first attempted via the record's ``media_type`` field; if
        that is absent the file extension is used as a fallback.

        Args:
            records: List of record dicts from fetch_records

        Returns:
            Dict with keys "audio", "image", "video", "file", each mapping to a
            list of dicts: {url, filename, media_type, created_at, published_date}
        """
        import os as _os

        t0 = time.monotonic()
        IMAGE_EXTS = {".jpg", ".jpeg", ".png", ".gif", ".webp", ".svg", ".bmp", ".tiff"}
        VIDEO_EXTS = {".mp4", ".mov", ".avi", ".mkv", ".webm", ".flv", ".wmv", ".m4v"}
        AUDIO_EXTS = {".mp3", ".wav", ".ogg", ".aac", ".flac", ".m4a", ".opus", ".weba"}
        TEXT_EXTS = {".txt", ".pdf", ".doc", ".docx", ".odt", ".rtf", ".csv", ".xls", ".xlsx"}

        buckets: dict[str, list[dict[str, Any]]] = {
            "audio": [],
            "image": [],
            "video": [],
            "text": [],
            "file": [],
        }

        seen_ids: set[str] = set()

        for record in records:
            # Deduplicate by record uid (Corpus API uses "uid" as the primary key)
            rec_id = str(record.get("uid") or record.get("id") or "")
            if rec_id and rec_id in seen_ids:
                continue
            if rec_id:
                seen_ids.add(rec_id)

            # Try multiple URL fields — Corpus uses different field names per media type
            url = (
                record.get("file_url")
                or record.get("url")
                or record.get("image_url")
                or record.get("video_url")
                or record.get("audio_url")
                or record.get("record_url")
                or record.get("media_url")
                or ""
            )
            # Don't skip records with no URL — still count and classify them;
            # some media types (e.g. images) may not populate file_url.

            media_type: str = (record.get("media_type") or "").lower().strip()

            # Determine bucket from media_type first, then file extension
            if media_type == "audio":
                bucket = "audio"
            elif media_type in ("image", "photo", "picture"):
                bucket = "image"
            elif media_type == "video":
                bucket = "video"
            elif media_type == "text":
                bucket = "text"
            elif media_type in ("document", "doc"):
                # Corpus "document" type maps to our Documents (file) bucket
                bucket = "file"
            else:
                ext = _os.path.splitext(url.split("?")[0])[-1].lower()
                if ext in AUDIO_EXTS:
                    bucket = "audio"
                elif ext in IMAGE_EXTS:
                    bucket = "image"
                elif ext in VIDEO_EXTS:
                    bucket = "video"
                elif ext in TEXT_EXTS:
                    bucket = "text"
                else:
                    bucket = "file"

            entry: dict[str, Any] = {
                "url": url,
                "filename": record.get("file_name")
                or record.get("filename")
                or url.split("/")[-1].split("?")[0]
                or "file",
                "media_type": bucket,
                "created_at": record.get("created_at", ""),
                "published_date": record.get("published_date", ""),
            }
            buckets[bucket].append(entry)

        logger.debug(
            "[Corpus] extract_all_media records=%d audio=%d image=%d video=%d text=%d file=%d extract_time=%.2fs",
            len(records),
            len(buckets["audio"]),
            len(buckets["image"]),
            len(buckets["video"]),
            len(buckets["text"]),
            len(buckets["file"]),
            time.monotonic() - t0,
        )
        return buckets
