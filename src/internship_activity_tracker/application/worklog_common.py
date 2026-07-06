"""
Shared helpers for the weekly worklog approval tiers (faculty + mentor).

Both `worklog_faculty_approval_service.py` and `worklog_mentor_approval_service.py`
gate their approve/reject action on the same rule: every expected daily worklog
entry for the week must already be self-approved by the intern (see #52/#53's
`WorkLog.status == "self_approved"`).
"""

from __future__ import annotations

from datetime import date, timedelta

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from internship_activity_tracker.application.exceptions import ConflictError
from internship_activity_tracker.infrastructure.models import WorkLog


def normalize_week_start(week_start_date: date) -> date:
    """Validate that a date is a Monday — the ISO-week convention used across worklog approvals."""
    if week_start_date.weekday() != 0:
        raise ConflictError("week_start_date must be a Monday (the start of an ISO week).")
    return week_start_date


def expected_entry_dates_for_week(week_start_date: date) -> list[date]:
    """
    The calendar dates a worklog entry is expected for, given the week's Monday.

    Assumption: Monday–Friday (5 weekdays) count as expected workdays — adjust
    this if the internship program also expects weekend logging.
    """
    return [week_start_date + timedelta(days=offset) for offset in range(5)]


def is_week_fully_self_approved(session: Session, user_id: int, week_start_date: date) -> bool:
    """Has the intern self-approved every expected daily worklog entry for this week?"""
    expected_dates = expected_entry_dates_for_week(week_start_date)
    self_approved_count = session.scalar(
        select(func.count())
        .select_from(WorkLog)
        .where(
            WorkLog.user_id == user_id,
            WorkLog.status == "self_approved",
            WorkLog.log_date.in_(expected_dates),
        )
    )
    return self_approved_count == len(expected_dates)
