from __future__ import annotations

from dataclasses import dataclass
from datetime import date
from typing import Any

DEFAULT_AT_RISK_STREAK = 3


@dataclass(frozen=True)
class DeadlineSignal:
    """One user's status for one deadline on one day."""

    user_id: str
    user_name: str
    deadline_type: str
    date_key: str
    completed: bool
    batch_id: int | None = None
    batch_name: str = ""
    metadata: dict[str, Any] | None = None


def _parse_date_key(value: str) -> date:
    return date.fromisoformat(value)


def _empty_pattern(signal: DeadlineSignal, *, at_risk_streak: int) -> dict[str, Any]:
    return {
        "user_id": signal.user_id,
        "user_name": signal.user_name,
        "batch_id": signal.batch_id,
        "batch_name": signal.batch_name,
        "deadline_type": signal.deadline_type,
        "missed_count": 0,
        "completed_count": 0,
        "current_miss_streak": 0,
        "longest_miss_streak": 0,
        "at_risk": False,
        "at_risk_threshold": at_risk_streak,
        "last_missed_date": None,
        "missed_dates": [],
        "date_statuses": [],
    }


def detect_deadline_miss_patterns(
    signals: list[DeadlineSignal],
    *,
    at_risk_streak: int = DEFAULT_AT_RISK_STREAK,
) -> dict[str, Any]:
    """Detect miss streaks for any daily deadline signal.

    The detector is intentionally deadline-type agnostic so standups,
    worklog approvals, leave prior-intimation, and future daily signals can
    share one pattern implementation.
    """
    if at_risk_streak < 1:
        raise ValueError("at_risk_streak must be at least 1")

    grouped: dict[tuple[str, str], list[DeadlineSignal]] = {}
    for signal in signals:
        grouped.setdefault((signal.deadline_type, signal.user_id), []).append(signal)

    patterns: list[dict[str, Any]] = []
    by_deadline_type: dict[str, dict[str, Any]] = {}

    for (deadline_type, _user_id), user_signals in sorted(grouped.items()):
        ordered = sorted(user_signals, key=lambda signal: _parse_date_key(signal.date_key))
        pattern = _empty_pattern(ordered[0], at_risk_streak=at_risk_streak)
        current_streak = 0
        longest_streak = 0

        for signal in ordered:
            if signal.completed:
                pattern["completed_count"] += 1
                current_streak = 0
                status = "completed"
            else:
                pattern["missed_count"] += 1
                current_streak += 1
                longest_streak = max(longest_streak, current_streak)
                pattern["missed_dates"].append(signal.date_key)
                pattern["last_missed_date"] = signal.date_key
                status = "missed"

            pattern["date_statuses"].append(
                {
                    "date": signal.date_key,
                    "status": status,
                    "completed": signal.completed,
                    "metadata": signal.metadata or {},
                }
            )

        pattern["current_miss_streak"] = current_streak
        pattern["longest_miss_streak"] = longest_streak
        pattern["at_risk"] = current_streak >= at_risk_streak
        patterns.append(pattern)

        summary = by_deadline_type.setdefault(
            deadline_type,
            {
                "deadline_type": deadline_type,
                "user_count": 0,
                "at_risk_count": 0,
                "missed_count": 0,
                "completed_count": 0,
            },
        )
        summary["user_count"] += 1
        summary["missed_count"] += pattern["missed_count"]
        summary["completed_count"] += pattern["completed_count"]
        if pattern["at_risk"]:
            summary["at_risk_count"] += 1

    return {
        "at_risk_streak": at_risk_streak,
        "total_patterns": len(patterns),
        "at_risk_count": sum(1 for pattern in patterns if pattern["at_risk"]),
        "by_deadline_type": sorted(by_deadline_type.values(), key=lambda item: item["deadline_type"]),
        "patterns": patterns,
    }
