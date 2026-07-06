"""Intern-owned daily worklog CRUD (#52) and self-approval (#53).

Every function here is scoped to the authenticated user acting on their own
rows — there is no cross-user access in this module (weekly review by faculty
or mentors lives in worklog_faculty_approval_service.py / worklog_mentor_approval_service.py).
"""

from __future__ import annotations

from datetime import date, datetime
from decimal import Decimal

from sqlalchemy import select
from sqlalchemy.orm import Session

from internship_activity_tracker.application.exceptions import ConflictError, ForbiddenError, NotFoundError
from internship_activity_tracker.application.serializers import worklog_to_dict
from internship_activity_tracker.infrastructure.models import User, WorkLog


def _reject_future_date(log_date: date) -> None:
    if log_date > date.today():
        raise ConflictError("Cannot log or self-approve a future date.")


def _to_decimal(hours_spent: float | None) -> Decimal | None:
    if hours_spent is None:
        return None
    return Decimal(str(hours_spent))


def _get_own_worklog(session: Session, actor: User, log_date: date) -> WorkLog | None:
    return session.scalar(select(WorkLog).where(WorkLog.user_id == actor.id, WorkLog.log_date == log_date))


def _get_own_worklog_by_id(session: Session, actor: User, worklog_id: int) -> WorkLog:
    worklog = session.get(WorkLog, worklog_id)
    if worklog is None:
        raise NotFoundError("Worklog entry not found.")
    if worklog.user_id != actor.id:
        raise ForbiddenError("You do not have access to this worklog entry.")
    return worklog


def list_my_worklogs(
    session: Session,
    actor: User,
    *,
    start_date: date | None = None,
    end_date: date | None = None,
) -> list[dict]:
    query = select(WorkLog).where(WorkLog.user_id == actor.id)
    if start_date:
        query = query.where(WorkLog.log_date >= start_date)
    if end_date:
        query = query.where(WorkLog.log_date <= end_date)
    query = query.order_by(WorkLog.log_date.desc())
    rows = session.scalars(query).all()
    return [worklog_to_dict(row) for row in rows]


def get_my_worklog(session: Session, actor: User, log_date: date) -> dict:
    worklog = _get_own_worklog(session, actor, log_date)
    if worklog is None:
        raise NotFoundError("No worklog entry for that date.")
    return worklog_to_dict(worklog)


def create_or_update_my_worklog(
    session: Session,
    actor: User,
    log_date: date,
    summary: str,
    hours_spent: float | None = None,
) -> dict:
    """Create today's/a past day's entry, or edit it while still in draft. One entry per (user, date)."""
    _reject_future_date(log_date)
    summary = (summary or "").strip()
    if not summary:
        raise ConflictError("summary cannot be empty.")

    now = datetime.utcnow()
    hours_decimal = _to_decimal(hours_spent)
    worklog = _get_own_worklog(session, actor, log_date)
    if worklog is not None:
        if worklog.status == "self_approved":
            raise ConflictError("This entry is self-approved and can no longer be edited.")
        worklog.summary = summary
        worklog.hours_spent = hours_decimal
        worklog.updated_at = now
    else:
        worklog = WorkLog(
            user_id=actor.id,
            log_date=log_date,
            summary=summary,
            hours_spent=hours_decimal,
            status="draft",
            created_at=now,
            updated_at=now,
        )
        session.add(worklog)

    session.flush()
    session.refresh(worklog)
    return worklog_to_dict(worklog)


def delete_my_worklog(session: Session, actor: User, log_date: date) -> None:
    worklog = _get_own_worklog(session, actor, log_date)
    if worklog is None:
        raise NotFoundError("No worklog entry for that date.")
    if worklog.status == "self_approved":
        raise ConflictError("This entry is self-approved and can no longer be deleted.")
    session.delete(worklog)


def self_approve_my_worklog(session: Session, actor: User, log_date: date) -> dict:
    """Lock in today's/a past day's entry as the record the weekly approvers will act on."""
    _reject_future_date(log_date)
    worklog = _get_own_worklog(session, actor, log_date)
    if worklog is None:
        raise NotFoundError("No worklog entry for that date. Create one before self-approving it.")
    if worklog.status == "self_approved":
        raise ConflictError("This entry is already self-approved.")

    now = datetime.utcnow()
    worklog.status = "self_approved"
    worklog.self_approved_at = now
    worklog.updated_at = now
    session.flush()
    session.refresh(worklog)
    return worklog_to_dict(worklog)
