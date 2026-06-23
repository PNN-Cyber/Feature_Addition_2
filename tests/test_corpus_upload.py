"""Tests for the Corpus upload proxy and client."""

from __future__ import annotations

import json
from unittest.mock import MagicMock, patch

import pytest
from fastapi.testclient import TestClient

from app.dependencies import (  # pyrefly: ignore [missing-import]
    get_corpus_token,
    get_current_user,
)
from app.main import app  # pyrefly: ignore [missing-import]
from app.routers.corpus import _parse_form_list  # pyrefly: ignore [missing-import]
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
        assert forwarded["category_ids"] == json.dumps(["cat1", "cat2"])
        assert forwarded["tags"] == json.dumps(["alice", "#standup"])
        assert "tagged_usernames" not in forwarded
        assert "hashtags" not in forwarded
        assert forwarded["user_id"] == "resolved-uuid"
