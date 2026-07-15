import pytest

from internship_activity_tracker.application.deadline_miss_service import (
    DeadlineSignal,
    detect_deadline_miss_patterns,
)


def test_detect_deadline_miss_patterns_groups_by_deadline_type_and_user() -> None:
    signals = [
        DeadlineSignal("alice", "Alice", "standup", "2026-07-01", False, batch_id=1, batch_name="Batch A"),
        DeadlineSignal("alice", "Alice", "standup", "2026-07-02", False, batch_id=1, batch_name="Batch A"),
        DeadlineSignal("alice", "Alice", "standup", "2026-07-03", False, batch_id=1, batch_name="Batch A"),
        DeadlineSignal("bob", "Bob", "worklog_self_approval", "2026-07-01", True, batch_id=1, batch_name="Batch A"),
        DeadlineSignal("bob", "Bob", "worklog_self_approval", "2026-07-02", False, batch_id=1, batch_name="Batch A"),
    ]

    result = detect_deadline_miss_patterns(signals)

    assert result["total_patterns"] == 2
    assert result["at_risk_count"] == 1

    alice = next(pattern for pattern in result["patterns"] if pattern["user_id"] == "alice")
    assert alice["deadline_type"] == "standup"
    assert alice["current_miss_streak"] == 3
    assert alice["longest_miss_streak"] == 3
    assert alice["at_risk"] is True
    assert alice["missed_dates"] == ["2026-07-01", "2026-07-02", "2026-07-03"]

    worklog_summary = next(
        item for item in result["by_deadline_type"] if item["deadline_type"] == "worklog_self_approval"
    )
    assert worklog_summary["user_count"] == 1
    assert worklog_summary["missed_count"] == 1


def test_detect_deadline_miss_patterns_resets_current_streak_after_correction() -> None:
    signals = [
        DeadlineSignal("alice", "Alice", "standup", "2026-07-01", False),
        DeadlineSignal("alice", "Alice", "standup", "2026-07-02", False),
        DeadlineSignal("alice", "Alice", "standup", "2026-07-03", True),
    ]

    result = detect_deadline_miss_patterns(signals, at_risk_streak=2)

    pattern = result["patterns"][0]
    assert pattern["current_miss_streak"] == 0
    assert pattern["longest_miss_streak"] == 2
    assert pattern["at_risk"] is False


def test_detect_deadline_miss_patterns_validates_threshold() -> None:
    with pytest.raises(ValueError, match="at_risk_streak"):
        detect_deadline_miss_patterns([], at_risk_streak=0)
