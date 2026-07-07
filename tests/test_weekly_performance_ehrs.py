from __future__ import annotations

from unittest.mock import MagicMock, patch

# pyrefly: ignore [missing-import]
from app.schemas.weekly_performance import WeeklyActivityResponse
from internship_activity_tracker.application import weekly_performance_service
from internship_activity_tracker.services.weekly_performance.models import WeeklyActivity


class DummyUser:
    def __init__(self, gitlab_username, corpus_username, name, global_username=None, global_email=None):
        self.gitlab_username = gitlab_username
        self.corpus_username = corpus_username
        self.name = name
        self.global_username = global_username
        self.global_email = global_email


def test_get_single_weekly_activity_with_ehrs():
    user = DummyUser("jdoe", "jdoe_corpus", "John Doe")
    gitlab_client = MagicMock()

    # Mock gitlab aggregator
    mock_activity = WeeklyActivity(
        intern_name="John Doe",
        gitlab_username="jdoe",
        corpus_uid="jdoe_corpus",
        daily_data={},
        total_weekly_time=0,
    )

    # Mock EHRS client profile and camps
    mock_profile = {
        "name": "John Doe",
        "email": "jdoe@example.com",
        "phone_number": "9876543210",
        "badges": [{"name": "Camp Legend", "description": "Helped at 10 camps", "issued_at": "2026-06-01"}],
    }
    mock_camps = [
        {
            "camp_id": 1,
            "camp_name": "Camp A",
            "camp_date": "2026-07-05",
            "camp_location": "Hyderabad",
            "role": "Volunteer",
            "login_time": "2026-07-05T09:30:00Z",
            "logout_time": "2026-07-05T17:45:00Z",
            "attendance_status": "present",
            "signup_status": "confirmed",
        }
    ]

    with patch(
        "internship_activity_tracker.application.weekly_performance_service.aggregate_intern_data",
        return_value=mock_activity,
    ):
        with patch(
            "internship_activity_tracker.infrastructure.ehrs.client.EHRSClient.get_volunteer_profile",
            return_value=mock_profile,
        ):
            with patch(
                "internship_activity_tracker.infrastructure.ehrs.client.EHRSClient.get_volunteer_camps",
                return_value=mock_camps,
            ):
                res = weekly_performance_service.get_single_weekly_activity(
                    user,
                    gitlab_client,
                    corpus_token=None,
                    ehrs_token="ehrs_token_xyz",
                    start_date="2026-07-01",
                    end_date="2026-07-07",
                )

    assert isinstance(res, WeeklyActivityResponse)
    assert res.ehrs_fetched is True
    assert len(res.ehrs_badges) == 1
    assert res.ehrs_badges[0].name == "Camp Legend"

    # Camp date bucket check
    assert "2026-07-05" in res.daily_data
    day_data = res.daily_data["2026-07-05"]
    assert len(day_data.ehrs.camps) == 1
    assert day_data.ehrs.camps[0].camp_name == "Camp A"

    # Login and Logout hours checks (converted to IST: UTC+5:30)
    # 09:30 UTC -> 15:00 IST -> Hour 15
    # 17:45 UTC -> 23:15 IST -> Hour 23
    assert 15 in day_data.gitlab.active_hours
    assert 23 in day_data.gitlab.active_hours

    # Events checks
    events_15 = day_data.gitlab.events_by_hour["15"]
    assert len(events_15) == 1
    assert "Login" in events_15[0]["title"]
    assert events_15[0]["type"] == "ehrs"

    events_23 = day_data.gitlab.events_by_hour["23"]
    assert len(events_23) == 1
    assert "Logout" in events_23[0]["title"]
    assert events_23[0]["type"] == "ehrs"


def test_get_batch_weekly_activity_with_ehrs():
    db_session = MagicMock()
    actor = DummyUser("mentor1", "mentor_corpus", "Mentor One")
    # Make actor match the intern in gitlab_username
    actor.gitlab_username = "jdoe"

    interns = [
        MagicMock(
            gitlab_username="jdoe",
            corpus_username="jdoe_corpus",
            name="John Doe",
            global_username=None,
            global_email=None,
        )
    ]
    gitlab_client = MagicMock()

    mock_activity = WeeklyActivity(
        intern_name="John Doe",
        gitlab_username="jdoe",
        corpus_uid="jdoe_corpus",
        daily_data={},
        total_weekly_time=0,
    )

    mock_profile = {
        "name": "John Doe",
        "email": "jdoe@example.com",
        "phone_number": "9876543210",
        "badges": [],
    }
    mock_camps = [
        {
            "camp_id": 2,
            "camp_name": "Camp B",
            "camp_date": "2026-07-06",
            "camp_location": "Guntur",
            "role": "Coordinator",
            "login_time": None,
            "logout_time": None,
            "attendance_status": "present",
            "signup_status": "confirmed",
        }
    ]

    with patch(
        "internship_activity_tracker.application.weekly_performance_service.aggregate_batch_interns",
        return_value=[mock_activity],
    ):
        with patch(
            "internship_activity_tracker.infrastructure.ehrs.client.EHRSClient.get_volunteer_profile",
            return_value=mock_profile,
        ):
            with patch(
                "internship_activity_tracker.infrastructure.ehrs.client.EHRSClient.get_volunteer_camps",
                return_value=mock_camps,
            ):
                res = weekly_performance_service.get_batch_weekly_activity(
                    db_session,
                    actor,
                    gitlab_client,
                    interns,
                    start_date="2026-07-01",
                    end_date="2026-07-07",
                    allowed_usernames=None,
                    corpus_token=None,
                    ehrs_token="ehrs_token_xyz",
                )

    assert len(res) == 1
    intern_res = res[0]
    assert intern_res.ehrs_fetched is True
    assert "2026-07-06" in intern_res.daily_data
    day_data = intern_res.daily_data["2026-07-06"]
    assert len(day_data.ehrs.camps) == 1
    assert day_data.ehrs.camps[0].camp_name == "Camp B"
