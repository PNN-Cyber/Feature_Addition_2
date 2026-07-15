from __future__ import annotations

import pytest

from internship_activity_tracker.application.exceptions import NotFoundError
from internship_activity_tracker.application.moodle_service import get_training_progress


class FakeMoodleClient:
    """Duck-typed stand-in for MoodleClient — no network, no requests-mock needed."""

    def __init__(self, *, user=None, enrolled=None, completion=None, activities=None, grades=None):
        self._user = user
        self._enrolled = enrolled or []
        self._completion = completion or {}
        self._activities = activities or {}
        self._grades = grades or {}

    def get_user_by_email(self, email):
        return self._user

    def get_enrolled_courses(self, userid):
        return self._enrolled

    def get_course_completion_status(self, courseid, userid):
        return self._completion.get(courseid, {})

    def get_activities_completion_status(self, courseid, userid):
        return self._activities.get(courseid, {})

    def get_grade_items(self, courseid, userid):
        return self._grades.get(courseid, {})


def test_user_not_found_raises(monkeypatch):
    monkeypatch.setenv("MOODLE_TRAINING_COURSE_IDS", "1,2")
    client = FakeMoodleClient(user=None)
    with pytest.raises(NotFoundError, match="No Moodle account"):
        get_training_progress(client, "nobody@example.com")  # pyrefly: ignore [bad-argument-type]


def test_only_training_courses_included(monkeypatch):
    monkeypatch.setenv("MOODLE_TRAINING_COURSE_IDS", "1,2")
    client = FakeMoodleClient(
        user={"id": 42},
        enrolled=[
            {"id": 1, "fullname": "Onboarding"},
            {"id": 2, "fullname": "Python Basics"},
            {"id": 3, "fullname": "Unrelated Hobby Course"},
        ],
    )
    result = get_training_progress(client, "alice@example.com")  # pyrefly: ignore [bad-argument-type]
    assert result["moodle_userid"] == 42
    course_ids = [c["course_id"] for c in result["courses"]]
    assert course_ids == [1, 2]
    assert 3 not in course_ids


def test_enrolled_but_not_configured_as_training_excluded(monkeypatch):
    monkeypatch.setenv("MOODLE_TRAINING_COURSE_IDS", "1")
    client = FakeMoodleClient(user={"id": 5}, enrolled=[{"id": 1, "fullname": "Onboarding"}])
    result = get_training_progress(client, "alice@example.com")  # pyrefly: ignore [bad-argument-type]
    assert len(result["courses"]) == 1


def test_configured_but_not_enrolled_excluded(monkeypatch):
    monkeypatch.setenv("MOODLE_TRAINING_COURSE_IDS", "1,99")
    client = FakeMoodleClient(user={"id": 5}, enrolled=[{"id": 1, "fullname": "Onboarding"}])
    result = get_training_progress(client, "alice@example.com")  # pyrefly: ignore [bad-argument-type]
    assert [c["course_id"] for c in result["courses"]] == [1]


def test_completion_percentage_computed(monkeypatch):
    monkeypatch.setenv("MOODLE_TRAINING_COURSE_IDS", "1")
    client = FakeMoodleClient(
        user={"id": 5},
        enrolled=[{"id": 1, "fullname": "Onboarding"}],
        completion={
            1: {
                "completionstatus": {
                    "completions": [{"complete": True}, {"complete": True}, {"complete": False}, {"complete": False}]
                }
            }
        },
        activities={1: {"statuses": [{"cmid": 10, "state": 1}]}},
        grades={1: {"usergrades": [{"courseid": 1, "grade": "85.00"}]}},
    )
    result = get_training_progress(client, "alice@example.com")  # pyrefly: ignore [bad-argument-type]
    course = result["courses"][0]
    assert course["completion_percentage"] == 50.0
    assert course["activities"] == [{"cmid": 10, "state": 1}]
    assert course["grades"] == {"usergrades": [{"courseid": 1, "grade": "85.00"}]}


def test_no_completions_yields_zero_percent(monkeypatch):
    monkeypatch.setenv("MOODLE_TRAINING_COURSE_IDS", "1")
    client = FakeMoodleClient(user={"id": 5}, enrolled=[{"id": 1, "fullname": "Onboarding"}])
    result = get_training_progress(client, "alice@example.com")  # pyrefly: ignore [bad-argument-type]
    assert result["courses"][0]["completion_percentage"] == 0.0
