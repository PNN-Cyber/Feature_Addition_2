import pytest

from internship_activity_tracker.application.weekly_performance_service import compute_suggested_grade


def test_compute_suggested_grade_weights_reciprocity_ratio():
    result = compute_suggested_grade(
        punctuality=80,
        worklog_maintenance=90,
        faculty_evaluation=70,
        mentor_evaluation=100,
        reciprocity_ratio=0.5,
    )

    assert result["components"]["reciprocity_ratio"] == 50
    assert result["weights"]["reciprocity_ratio"] == pytest.approx(0.10)
    assert result["score"] == 81.5


def test_compute_suggested_grade_accepts_configured_weights():
    result = compute_suggested_grade(
        punctuality=0,
        worklog_maintenance=0,
        faculty_evaluation=0,
        mentor_evaluation=0,
        reciprocity_ratio=1,
        weights={
            "punctuality": 0,
            "worklog_maintenance": 0,
            "faculty_evaluation": 0,
            "mentor_evaluation": 0,
            "reciprocity_ratio": 1,
        },
    )

    assert result["score"] == 100
