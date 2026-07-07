from __future__ import annotations

from unittest.mock import MagicMock, patch

import pytest

from internship_activity_tracker.infrastructure.ehrs.client import EHRSClient


def _mock_response(json_data, status_code=200):
    resp = MagicMock()
    resp.status_code = status_code
    resp.json.return_value = json_data
    resp.raise_for_status = MagicMock()
    return resp


def test_login_stores_token():
    client = EHRSClient(base_url="https://api.example.com")
    with patch("requests.post", return_value=_mock_response({"access_token": "ehrs_tok_123"})) as mock_post:
        token = client.login("9876543210", "secret")
    assert token == "ehrs_tok_123"
    assert client.token == "ehrs_tok_123"
    mock_post.assert_called_once()


def test_login_without_token_raises():
    client = EHRSClient()
    with patch("requests.post", return_value=_mock_response({"error": "Invalid credentials"})):
        with pytest.raises(Exception, match="access token not found"):
            client.login("9876543210", "wrong")


def test_call_caches_repeat_requests():
    client = EHRSClient()
    client.token = "ehrs_tok_123"
    mock_profile = {"id": 1, "name": "Alice"}
    with patch("requests.get", return_value=_mock_response(mock_profile)) as mock_get:
        client.get_volunteer_profile()
        client.get_volunteer_profile()
    assert mock_get.call_count == 1
