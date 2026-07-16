"""Tests for the Corpus upload proxy and client."""

from __future__ import annotations

import json
from unittest.mock import MagicMock, patch

import pytest
from fastapi import HTTPException
from fastapi.testclient import TestClient

from app.dependencies import (  # pyrefly: ignore [missing-import]
    get_corpus_token,
    get_current_user,
)
from app.main import app  # pyrefly: ignore [missing-import]
from app.routers.corpus import _parse_form_list, _resolve_language_code  # pyrefly: ignore [missing-import]
from internship_activity_tracker.infrastructure.corpus.client import CorpusClient
from internship_activity_tracker.infrastructure.models import User


class _FakeForm:
    """Minimal Form-like object for testing _parse_form_list."""

    def __init__(self, data: dict[str, list[str]]) -> None:
        self._data = data

    def getlist(self, key: str) -> list[str]:
        return self._data.get(key, [])


def test_parse_form_list_decodes_json_array() -> None:
    form = _FakeForm({"category_ids": ['["a", "b", "c"]']})
    assert _parse_form_list(form, "category_ids") == ["a", "b", "c"]


def test_parse_form_list_falls_back_to_bracket_key() -> None:
    form = _FakeForm({"category_ids[]": ["a", "b"]})
    assert _parse_form_list(form, "category_ids") == ["a", "b"]


def test_parse_form_list_keeps_plain_values() -> None:
    form = _FakeForm({"category_ids": ["a", "b"]})
    assert _parse_form_list(form, "category_ids") == ["a", "b"]


def test_parse_form_list_skips_empty_and_none() -> None:
    form = _FakeForm({"category_ids": ['["a", null, ""]']})
    assert _parse_form_list(form, "category_ids") == ["a"]


def test_parse_form_list_handles_invalid_json() -> None:
    form = _FakeForm({"category_ids": ["[not-json"]})
    assert _parse_form_list(form, "category_ids") == ["[not-json"]


def test_finalize_upload_json_encodes_lists() -> None:
    client = CorpusClient(base_url="https://example.com")
    client.token = "token"

    with patch("internship_activity_tracker.infrastructure.corpus.client.requests.post") as mock_post:
        mock_response = MagicMock()
        mock_response.json.return_value = {"id": "rec1"}
        mock_response.raise_for_status.return_value = None
        mock_post.return_value = mock_response

        client.finalize_upload(
            {
                "upload_uuid": "uuid",
                "title": "Test",
                "description": "A test recording",
                "category_ids": ["cat1", "cat2"],
                "tags": ["user1", "user2"],
                "tagged_usernames": ["user1"],
                "hashtags": ["#standup"],
                "user_id": "user-uuid",
                "media_type": "audio",
                "latitude": 17.44,
                "longitude": 78.35,
                "use_uid_filename": "false",
                "total_chunks": 1,
                "filename": "test.webm",
                "release_rights": "creator",
                "language": "english",
            }
        )

        call_args = mock_post.call_args
        assert call_args is not None
        data = call_args.kwargs["data"]
        assert data["category_ids"] == '["cat1", "cat2"]'
        assert data["tags"] == '["user1", "user2"]'
        assert data["tagged_usernames"] == '["user1"]'
        assert data["hashtags"] == '["#standup"]'
        assert data["title"] == "Test"


def test_finalize_upload_sends_dicts_as_json_strings() -> None:
    client = CorpusClient(base_url="https://example.com")
    client.token = "token"

    with patch("internship_activity_tracker.infrastructure.corpus.client.requests.post") as mock_post:
        mock_response = MagicMock()
        mock_response.json.return_value = {"id": "rec1"}
        mock_response.raise_for_status.return_value = None
        mock_post.return_value = mock_response

        client.finalize_upload({"metadata": {"foo": "bar"}})

        data = mock_post.call_args.kwargs["data"]
        assert data["metadata"] == '{"foo": "bar"}'


@pytest.fixture
def api_client() -> TestClient:  # pyrefly: ignore [bad-return]
    app.dependency_overrides[get_current_user] = lambda: User(
        id=1, name="Alice", corpus_username="alice", role="intern"
    )
    app.dependency_overrides[get_corpus_token] = lambda: "token"
    client = TestClient(app)
    try:
        yield client
    finally:
        app.dependency_overrides.clear()


def test_finalize_upload_endpoint_parses_categories_and_resolves_user(
    api_client: TestClient,
) -> None:
    with patch("app.routers.corpus.CorpusClient") as MockClient:
        instance = MockClient.return_value
        instance._resolve_user_to_uuid.return_value = "resolved-uuid"
        instance.fetch_languages.return_value = [
            {"name": "English", "code": "en"},
            {"name": "Telugu", "code": "te"},
        ]
        instance.resolve_standup_category_ids.return_value = {
            "Internship": "cat-intern",
            "Stand-Up": "cat-standup",
        }
        instance.finalize_upload.return_value = {"id": "rec1"}

        response = api_client.post(
            "/api/corpus/records/upload",
            data={
                "upload_uuid": "uuid",
                "title": "Test",
                "description": "A test recording for the standup tracker",
                "category_ids": '["cat1", "cat2"]',
                "tags": '["alice", "#standup"]',
                "user_id": "alice",
                "media_type": "audio",
                "latitude": "17.44",
                "longitude": "78.35",
                "use_uid_filename": "false",
                "total_chunks": "1",
                "filename": "test.webm",
                "release_rights": "creator",
                "language": "english",
            },
        )

        assert response.status_code == 200
        instance._resolve_user_to_uuid.assert_called_once_with("alice")

        forwarded = instance.finalize_upload.call_args[0][0]
        assert forwarded["category_ids"] == json.dumps(["cat-intern", "cat-standup"])
        assert forwarded["tagged_usernames"] == json.dumps(["alice", "#standup"])
        assert "tags" not in forwarded
        assert "hashtags" not in forwarded
        assert forwarded["user_id"] == "resolved-uuid"
        assert forwarded["language"] == "en"


def _valid_payload() -> dict[str, str]:
    return {
        "upload_uuid": "uuid",
        "title": "Test",
        "description": "A test recording for the standup tracker",
        "category_ids": '["cat1", "cat2"]',
        "tags": '["alice", "#standup"]',
        "user_id": "alice",
        "media_type": "audio",
        "latitude": "17.44",
        "longitude": "78.35",
        "use_uid_filename": "false",
        "total_chunks": "1",
        "filename": "test.webm",
        "release_rights": "creator",
        "language": "english",
    }


def test_finalize_upload_missing_upload_uuid_returns_422(api_client: TestClient) -> None:
    payload = _valid_payload()
    del payload["upload_uuid"]
    response = api_client.post("/api/corpus/records/upload", data=payload)
    assert response.status_code == 422
    assert "upload_uuid" in response.text.lower()


def test_finalize_upload_blank_title_returns_422(api_client: TestClient) -> None:
    payload = _valid_payload()
    payload["title"] = ""
    response = api_client.post("/api/corpus/records/upload", data=payload)
    assert response.status_code == 422
    assert "title" in response.text.lower()


def test_finalize_upload_blank_description_returns_422(api_client: TestClient) -> None:
    payload = _valid_payload()
    payload["description"] = ""
    response = api_client.post("/api/corpus/records/upload", data=payload)
    assert response.status_code == 422
    assert "description" in response.text.lower()


def test_finalize_upload_non_integer_total_chunks_returns_422(api_client: TestClient) -> None:
    payload = _valid_payload()
    payload["total_chunks"] = "not-a-number"
    response = api_client.post("/api/corpus/records/upload", data=payload)
    assert response.status_code == 422
    assert "total_chunks" in response.text.lower()


def test_finalize_upload_invalid_latitude_returns_422(api_client: TestClient) -> None:
    payload = _valid_payload()
    payload["latitude"] = "not-a-float"
    response = api_client.post("/api/corpus/records/upload", data=payload)
    assert response.status_code == 422
    assert "latitude" in response.text.lower()


def test_finalize_upload_invalid_longitude_returns_422(api_client: TestClient) -> None:
    payload = _valid_payload()
    payload["longitude"] = "not-a-float"
    response = api_client.post("/api/corpus/records/upload", data=payload)
    assert response.status_code == 422
    assert "longitude" in response.text.lower()


def test_resolve_standup_category_ids_resolves_both(monkeypatch: pytest.MonkeyPatch) -> None:
    from internship_activity_tracker.infrastructure.corpus import client as corpus_client

    corpus_client._CATEGORY_CACHE.clear()

    class FakeResponse:
        def raise_for_status(self):
            return None

        def json(self):
            return [
                {"id": "cat-intern", "name": "Internship"},
                {"id": "cat-standup", "name": "Stand-Up"},
            ]

    def fake_get(url, headers=None, timeout=None, params=None):
        return FakeResponse()

    monkeypatch.setattr(corpus_client.requests, "get", fake_get)

    c = corpus_client.CorpusClient("https://example.com")
    c.token = "token"
    result = c.resolve_standup_category_ids()
    assert result == {"Internship": "cat-intern", "Stand-Up": "cat-standup"}


def test_resolve_language_code_accepts_language_name() -> None:
    client = MagicMock()
    client.fetch_languages.return_value = [
        {"name": "English", "code": "en"},
        {"name": "Telugu", "code": "te"},
    ]

    assert _resolve_language_code(client, "telugu") == "te"


def test_resolve_language_code_accepts_existing_code() -> None:
    client = MagicMock()
    client.fetch_languages.return_value = [
        {"name": "English", "code": "en"},
        {"name": "Telugu", "code": "te"},
    ]

    assert _resolve_language_code(client, "en") == "en"


def test_resolve_language_code_rejects_unknown_language() -> None:
    client = MagicMock()
    client.fetch_languages.return_value = [{"name": "English", "code": "en"}]

    with pytest.raises(HTTPException) as exc_info:
        _resolve_language_code(client, "klingon")

    assert exc_info.value.status_code == 422
    assert "Unknown language" in str(exc_info.value.detail)


def test_get_languages_proxy_returns_corpus_languages(api_client: TestClient) -> None:
    with patch("app.routers.corpus.CorpusClient") as MockClient:
        instance = MockClient.return_value
        instance.fetch_languages.return_value = [{"name": "English", "code": "en"}]

        response = api_client.get("/api/corpus/proxy/api/v1/languages")

    assert response.status_code == 200
    assert response.json() == [{"name": "English", "code": "en"}]


def test_resolve_standup_category_ids_raises_when_missing(monkeypatch: pytest.MonkeyPatch) -> None:
    from internship_activity_tracker.infrastructure.corpus import client as corpus_client

    corpus_client._CATEGORY_CACHE.clear()

    class FakeResponse:
        def raise_for_status(self):
            return None

        def json(self):
            return [{"id": "cat-other", "name": "Other"}]

    def fake_get(url, headers=None, timeout=None, params=None):
        return FakeResponse()

    monkeypatch.setattr(corpus_client.requests, "get", fake_get)

    c = corpus_client.CorpusClient("https://example.com")
    c.token = "token"
    with pytest.raises(Exception, match="Could not resolve category 'Internship'"):
        c.resolve_standup_category_ids()


def test_fetch_institution(monkeypatch: pytest.MonkeyPatch) -> None:
    from internship_activity_tracker.infrastructure.corpus import client as corpus_client

    class FakeResponse:
        def raise_for_status(self):
            return None

        def json(self):
            return {"id": "inst-1", "college_name": "Swecha College"}

    calls = {}

    def fake_get(url, headers=None, timeout=None, params=None):
        calls["url"] = url
        calls["headers"] = headers
        calls["timeout"] = timeout
        calls["params"] = params
        return FakeResponse()

    monkeypatch.setattr(corpus_client.requests, "get", fake_get)

    c = corpus_client.CorpusClient("https://example.com")
    result = c.fetch_institution("inst-1", token="token")

    assert result == {"id": "inst-1", "college_name": "Swecha College"}
    assert calls["url"] == "https://example.com/api/v1/institutions/inst-1"
    assert calls["headers"] == {"Authorization": "Bearer token", "Accept": "application/json"}
    assert calls["timeout"] == corpus_client.DEFAULT_TIMEOUT


def test_finalize_upload_auto_injects_standup_categories(api_client: TestClient) -> None:
    with patch("app.routers.corpus.CorpusClient") as MockClient:
        instance = MockClient.return_value
        instance._resolve_user_to_uuid.return_value = "resolved-uuid"
        instance.fetch_languages.return_value = [{"name": "English", "code": "en"}]
        instance.resolve_standup_category_ids.return_value = {
            "Internship": "cat-intern",
            "Stand-Up": "cat-standup",
        }
        instance.finalize_upload.return_value = {"id": "rec1"}

        response = api_client.post(
            "/api/corpus/records/upload",
            data={
                "upload_uuid": "uuid",
                "title": "Test",
                "description": "A test recording",
                "category_ids": '["ignored-cat"]',
                "tags": '["alice"]',
                "user_id": "alice",
                "media_type": "audio",
                "latitude": "17.44",
                "longitude": "78.35",
                "use_uid_filename": "false",
                "total_chunks": "1",
                "filename": "test.webm",
                "release_rights": "creator",
                "language": "english",
            },
        )

        assert response.status_code == 200
        forwarded = instance.finalize_upload.call_args[0][0]
        assert forwarded["category_ids"] == json.dumps(["cat-intern", "cat-standup"])
        assert forwarded["tagged_usernames"] == json.dumps(["alice"])
        assert forwarded["language"] == "en"
        assert forwarded["user_id"] == "resolved-uuid"


def test_finalize_upload_fails_when_categories_unresolvable(api_client: TestClient) -> None:
    with patch("app.routers.corpus.CorpusClient") as MockClient:
        instance = MockClient.return_value
        instance.resolve_standup_category_ids.side_effect = Exception("Category 'Internship' not found")

        response = api_client.post(
            "/api/corpus/records/upload",
            data=_valid_payload(),
        )

        assert response.status_code == 502
        assert "Internship" in response.text
