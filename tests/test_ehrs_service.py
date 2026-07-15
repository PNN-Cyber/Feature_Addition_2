from __future__ import annotations

from unittest.mock import MagicMock

from internship_activity_tracker.application import ehrs_service


def test_get_volunteer_participation():
    mock_client = MagicMock()
    mock_client.get_volunteer_profile.return_value = {
        "name": "Alice Smith",
        "email": "alice@example.com",
        "phone_number": "9876543210",
        "badges": [{"name": "Camp Master", "description": "Superb camp organization", "issued_at": "2026-06-01"}],
    }
    mock_client.get_volunteer_camps.return_value = [
        {
            "camp_id": 42,
            "camp_name": "Swecha MedCamp 1",
            "camp_date": "2026-06-10",
            "camp_location": "Secunderabad",
            "role": "Coordinator",
            "login_time": "2026-06-10T09:00:00Z",
            "logout_time": "2026-06-10T17:00:00Z",
            "attendance_status": "present",
            "signup_status": "confirmed",
        }
    ]

    result = ehrs_service.get_volunteer_participation(mock_client)

    assert result["volunteer_name"] == "Alice Smith"
    assert result["volunteer_email"] == "alice@example.com"
    assert result["volunteer_phone"] == "9876543210"

    assert len(result["badges"]) == 1
    assert result["badges"][0]["name"] == "Camp Master"
    assert result["badges"][0]["description"] == "Superb camp organization"

    assert len(result["camps"]) == 1
    assert result["camps"][0]["camp_id"] == 42
    assert result["camps"][0]["camp_name"] == "Swecha MedCamp 1"
    assert result["camps"][0]["role"] == "Coordinator"
