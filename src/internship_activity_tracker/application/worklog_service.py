from __future__ import annotations

from datetime import date, datetime
from decimal import Decimal

from sqlalchemy import select
from sqlalchemy.orm import Session

from internship_activity_tracker.application.exceptions import AppError, ConflictError, ForbiddenError, NotFoundError
from internship_activity_tracker.application.serializers import worklog_to_dict
from internship_activity_tracker.infrastructure.models import User, WorkLog


def create_worklog(
    session: Session,
    actor: User,
    *,
    log_date: date,
    summary: str,
    hours_spent: Decimal | None = None,
) -> dict:
    if actor.role != "intern":
        raise ForbiddenError("Only interns can record worklogs.")

    # Enforce the one-entry-per-day rule at the service layer with a clean error
    existing = session.scalar(select(WorkLog).where(WorkLog.user_id == actor.id, WorkLog.log_date == log_date))
    if existing is not None:
        raise ConflictError("A worklog entry already exists for this date.")

    now = datetime.now()
    worklog = WorkLog(
        user_id=actor.id,
        log_date=log_date,
        summary=summary,
        hours_spent=hours_spent,
        status="draft",
        created_at=now,
        updated_at=now,
    )
    session.add(worklog)
    session.flush()
    return worklog_to_dict(worklog)


def list_worklogs(session: Session, actor: User) -> list[dict]:
    if actor.role != "intern":
        raise ForbiddenError("Only interns can view their own worklogs.")

    query = select(WorkLog).where(WorkLog.user_id == actor.id).order_by(WorkLog.log_date.desc())
    worklogs = session.scalars(query).all()
    return [worklog_to_dict(w) for w in worklogs]


def update_worklog(
    session: Session,
    actor: User,
    worklog_id: int,
    *,
    summary: str | None = None,
    hours_spent: Decimal | None = None,
    status: str | None = None,
) -> dict:
    if actor.role != "intern":
        raise ForbiddenError("Only interns can update worklogs.")

    worklog = session.scalar(select(WorkLog).where(WorkLog.id == worklog_id))
    if worklog is None:
        raise NotFoundError("Worklog not found.")

    if worklog.user_id != actor.id:
        raise ForbiddenError("You cannot modify another user's worklog.")

    if worklog.status != "draft":
        raise ForbiddenError("Only draft worklogs can be edited.")

    if summary is not None:
        worklog.summary = summary
    if hours_spent is not None:
        worklog.hours_spent = hours_spent
    if status is not None:
        worklog.status = status

    worklog.updated_at = datetime.now()
    session.flush()
    return worklog_to_dict(worklog)


def delete_worklog(session: Session, actor: User, worklog_id: int) -> None:
    if actor.role != "intern":
        raise ForbiddenError("Only interns can delete worklogs.")

    worklog = session.scalar(select(WorkLog).where(WorkLog.id == worklog_id))
    if worklog is None:
        raise NotFoundError("Worklog not found.")

    if worklog.user_id != actor.id:
        raise ForbiddenError("You cannot delete another user's worklog.")

    if worklog.status != "draft":
        raise ForbiddenError("Only draft worklogs can be deleted.")

    session.delete(worklog)
    session.flush()


def approve_worklog(session: Session, actor: User, worklog_id: int) -> dict:
    if actor.role != "intern":
        raise ForbiddenError("Only interns can self-approve worklogs.")

    worklog = session.scalar(select(WorkLog).where(WorkLog.id == worklog_id))
    if worklog is None:
        raise NotFoundError("Worklog not found.")

    if worklog.user_id != actor.id:
        raise ForbiddenError("You cannot modify another user's worklog.")

    if worklog.status == "self_approved":
        raise ConflictError("Worklog is already self-approved.")

    if worklog.status != "draft":
        raise ForbiddenError("Only draft worklogs can be self-approved.")

    if worklog.log_date > date.today():
        raise AppError("Cannot self-approve a worklog for a future date.", status_code=400)

    now = datetime.now()
    worklog.status = "self_approved"
    worklog.self_approved_at = now
    worklog.updated_at = now
    session.flush()
    return worklog_to_dict(worklog)
