from __future__ import annotations

from unittest.mock import patch

from internship_activity_tracker.infrastructure.ehrs.client import EhrsClient


class _Response:
    def __init__(self, payload, status_code: int = 200):
        self._payload = payload
        self.status_code = status_code

    def json(self):
        return self._payload

    def raise_for_status(self):
        if self.status_code >= 400:
            import requests

            exc = requests.HTTPError("boom")
            exc.response = self
            raise exc


def test_ehrs_client_fetches_only_volunteer_participation_by_email() -> None:
    client = EhrsClient("https://ehrs.example")
    client.token = "token-1"

    def fake_get(url, headers=None, params=None, timeout=None):
        if url.endswith("/api/v1/users"):
            return _Response({"users": [{"id": 7, "email": "alice@example.com", "name": "Alice"}]})
        if url.endswith("/api/v1/volunteer/signup-status"):
            return _Response(
                {
                    "visits": [
                        {
                            "id": 1,
                            "camp_id": 10,
                            "camp_role": "volunteer",
                            "signup": True,
                            "attendance": True,
                            "login_time": "2026-07-01T04:00:00Z",
                            "logout_time": "2026-07-01T08:00:00Z",
                            "camp": {"camp_date": "2026-07-01", "location": "Village A"},
                            "patient_name": "must not leak",
                            "diagnosis": "must not leak",
                        },
                        {
                            "id": 2,
                            "camp_role": "patient",
                            "attendance": True,
                            "camp": {"camp_date": "2026-07-01", "location": "Village A"},
                        },
                        {
                            "id": 3,
                            "camp_role": "volunteer",
                            "attendance": True,
                            "camp": {"camp_date": "2026-06-01", "location": "Village B"},
                        },
                    ],
                    "badges": [
                        {
                            "id": 5,
                            "earned_at": "2026-07-01T09:00:00Z",
                            "badge": {"id": 4, "name": "First Camp", "criteria_type": "visits"},
                        }
                    ],
                }
            )
        return _Response({}, 404)

    with patch("internship_activity_tracker.infrastructure.ehrs.client.requests.get", side_effect=fake_get):
        result = client.fetch_volunteer_activity(
            "alice@example.com",
            start_date="2026-07-01",
            end_date="2026-07-31",
        )

    assert result["user"]["id"] == 7
    assert result["identity_warning"] is None
    assert len(result["visits"]) == 1
    visit = result["visits"][0]
    assert visit == {
        "visit_id": 1,
        "camp_id": 10,
        "camp_date": "2026-07-01",
        "location": "Village A",
        "camp_role": "volunteer",
        "signup": True,
        "attendance": True,
        "login_time": "2026-07-01T04:00:00+00:00",
        "logout_time": "2026-07-01T08:00:00+00:00",
    }
    assert "patient_name" not in visit
    assert "diagnosis" not in visit
    assert result["badges"] == [
        {
            "badge_id": 5,
            "name": "First Camp",
            "criteria_type": "visits",
            "earned_at": "2026-07-01T09:00:00+00:00",
        }
    ]


def test_ehrs_client_uses_token_without_login() -> None:
    client = EhrsClient("https://ehrs.example")
    client.token = "configured-token"

    with patch("internship_activity_tracker.infrastructure.ehrs.client.requests.post") as post:
        assert client._headers()["Authorization"] == "Bearer configured-token"

    post.assert_not_called()


def test_ehrs_client_enriches_missing_camp_metadata() -> None:
    client = EhrsClient("https://ehrs.example")
    client.token = "token-1"

    def fake_get(url, headers=None, params=None, timeout=None):
        if url.endswith("/api/v1/users"):
            return _Response({"id": 7, "email": "bob@example.com"})
        if url.endswith("/api/v1/volunteer/signup-status"):
            return _Response(
                {
                    "visits": [
                        {
                            "id": 9,
                            "camp_id": 22,
                            "camp_role": "volunteer",
                            "signup": True,
                            "attendance": True,
                        }
                    ]
                }
            )
        if url.endswith("/api/v1/camps/22"):
            return _Response({"id": 22, "camp_date": "2026-07-03", "location": "Village C"})
        return _Response({}, 404)

    with patch("internship_activity_tracker.infrastructure.ehrs.client.requests.get", side_effect=fake_get):
        result = client.fetch_volunteer_activity("bob@example.com")

    assert result["visits"][0]["camp_date"] == "2026-07-03"
    assert result["visits"][0]["location"] == "Village C"
