from __future__ import annotations

from unittest.mock import MagicMock, patch

import pytest

from internship_activity_tracker.infrastructure.moodle.client import MoodleClient


def _mock_response(json_data, status_code=200):
    resp = MagicMock()
    resp.status_code = status_code
    resp.json.return_value = json_data
    resp.raise_for_status = MagicMock()
    return resp


def test_login_stores_token():
    client = MoodleClient(base_url="https://learning.example.com", service_shortname="tracker")
    with patch("requests.post", return_value=_mock_response({"token": "tok123"})) as mock_post:
        token = client.login("alice", "secret")
    assert token == "tok123"
    assert client.token == "tok123"
    mock_post.assert_called_once()


def test_login_without_token_raises():
    client = MoodleClient()
    with patch("requests.post", return_value=_mock_response({"error": "Invalid credentials"})):
        with pytest.raises(Exception, match="Invalid credentials"):
            client.login("alice", "wrong")


def test_call_raises_on_moodle_error_envelope():
    """Moodle returns 200 OK with an {'exception': ...} body on failure, not a non-2xx status."""
    client = MoodleClient()
    client.token = "tok123"
    error_body = {"exception": "moodle_exception", "errorcode": "invalidparameter", "message": "bad param"}
    with patch("requests.get", return_value=_mock_response(error_body)):
        with pytest.raises(Exception, match="invalidparameter"):
            client._call("core_enrol_get_users_courses", userid=1, cache=False)


def test_call_flattens_list_params():
    client = MoodleClient()
    client.token = "tok123"
    with patch("requests.get", return_value=_mock_response([{"id": 1, "email": "a@example.com"}])) as mock_get:
        result = client.get_user_by_email("a@example.com")
    assert result == {"id": 1, "email": "a@example.com"}
    params = mock_get.call_args.kwargs["params"]
    assert params["values[0]"] == "a@example.com"
    assert params["field"] == "email"


def test_call_caches_repeat_requests():
    client = MoodleClient()
    client.token = "tok123"
    with patch("requests.get", return_value=_mock_response([{"id": 1, "fullname": "Onboarding"}])) as mock_get:
        client.get_enrolled_courses(1)
        client.get_enrolled_courses(1)
    assert mock_get.call_count == 1
