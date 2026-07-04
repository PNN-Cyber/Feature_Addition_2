from __future__ import annotations

from datetime import date

from internship_activity_tracker.application.hackathon_service import (
    PhaseInput,
    SubmissionInput,
    build_phase_submission_counts,
)


def test_build_phase_submission_counts_splits_statuses() -> None:
    phases = [
        PhaseInput(id=1, name="Ideation", start_date=date(2026, 7, 1), end_date=date(2026, 7, 3)),
        PhaseInput(id=2, name="Prototype", start_date=date(2026, 7, 4), end_date=date(2026, 7, 5)),
    ]
    submissions = [
        SubmissionInput(phase_id=1, status="accepted"),
        SubmissionInput(phase_id=1, status="approved"),
        SubmissionInput(phase_id=1, status="rejected"),
        SubmissionInput(phase_id=1, status="pending_review"),
        SubmissionInput(phase_id=1, status="submitted"),
        SubmissionInput(phase_id=2, status="declined"),
    ]

    result = build_phase_submission_counts(phases, submissions)

    assert result[0]["phase_name"] == "Ideation"
    assert result[0]["total_submissions"] == 5
    assert result[0]["accepted"] == 2
    assert result[0]["rejected"] == 1
    assert result[0]["pending"] == 2
    assert result[1]["total_submissions"] == 1
    assert result[1]["rejected"] == 1


def test_build_phase_submission_counts_includes_zero_submission_phase() -> None:
    phases = [
        PhaseInput(id=1, name="Ideation", start_date=date(2026, 7, 1), end_date=date(2026, 7, 3)),
        PhaseInput(id=2, name="Final", start_date=date(2026, 7, 6), end_date=date(2026, 7, 7)),
    ]
    submissions = [SubmissionInput(phase_id=1, status="accepted")]

    result = build_phase_submission_counts(phases, submissions)

    assert result[1] == {
        "phase_id": 2,
        "phase_name": "Final",
        "start_date": date(2026, 7, 6),
        "end_date": date(2026, 7, 7),
        "total_submissions": 0,
        "accepted": 0,
        "rejected": 0,
        "pending": 0,
    }
