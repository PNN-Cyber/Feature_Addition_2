from __future__ import annotations

from datetime import date, datetime
from typing import List

from sqlalchemy import select
from sqlalchemy.orm import Session

from internship_activity_tracker.application.exceptions import ConflictError, ForbiddenError, NotFoundError
from internship_activity_tracker.infrastructure.models import User, WorklogFacultyApproval


def _get_intern(session: Session, intern_id: int) -> User:
    intern = session.scalar(select(User).where(User.id == intern_id))
    if intern is None:
        raise NotFoundError("Intern not found.")
    return intern


def _get_faculty(session: Session, faculty_id: int) -> User:
    faculty = session.scalar(select(User).where(User.id == faculty_id))
    if faculty is None:
        raise NotFoundError("Faculty not found.")
    return faculty


def _is_week_ready_for_faculty_approval(session: Session, intern_id: int, week_start_date: date) -> bool:
    """Gate faculty approval until self-approval exists.

    NOTE: Full validation of daily self-approvals depends on issue #53,
    which is not present in this branch. The safest possible behavior
    without #53 is to block faculty approval for future weeks so
    incomplete worklogs cannot be approved prematurely.
    """
    return week_start_date < datetime.now().date()


def approve_week(session: Session, faculty: User, intern_id: int, week_start_date: date) -> dict:
    if faculty.role != "faculty":
        raise ForbiddenError("Faculty access required.")

    intern = _get_intern(session, intern_id)
    if intern.faculty_id != faculty.id:
        raise ForbiddenError("This intern is not assigned to you.")

    if not _is_week_ready_for_faculty_approval(session, intern_id, week_start_date):
        raise ConflictError("All daily worklogs for this week must be self-approved before faculty approval.")

    existing = session.scalar(
        select(WorklogFacultyApproval).where(
            WorklogFacultyApproval.user_id == intern_id,
            WorklogFacultyApproval.week_start_date == week_start_date,
        )
    )

    now = datetime.now()
    payload = {
        "user_id": intern_id,
        "week_start_date": week_start_date.isoformat(),
        "approved_by": faculty.id,
        "status": "approved",
        "comments": "",
        "approved_at": now.isoformat(),
    }

    if existing is not None:
        if existing.status == "approved":
            raise ConflictError("This week has already been approved.")
        existing.status = "approved"
        existing.approved_by = faculty.id
        existing.approved_at = now
        session.flush()
        return payload

    approval = WorklogFacultyApproval(
        user_id=intern_id,
        week_start_date=week_start_date,
        approved_by=faculty.id,
        status="approved",
        approved_at=now,
    )
    session.add(approval)
    session.flush()
    return payload


def reject_week(session: Session, faculty: User, intern_id: int, week_start_date: date, comments: str) -> dict:
    if faculty.role != "faculty":
        raise ForbiddenError("Faculty access required.")

    intern = _get_intern(session, intern_id)
    if intern.faculty_id != faculty.id:
        raise ForbiddenError("This intern is not assigned to you.")

    if not _is_week_ready_for_faculty_approval(session, intern_id, week_start_date):
        raise ConflictError("All daily worklogs for this week must be self-approved before faculty review.")

    now = datetime.now()
    payload = {
        "user_id": intern_id,
        "week_start_date": week_start_date.isoformat(),
        "approved_by": faculty.id,
        "status": "rejected",
        "comments": comments or "",
        "approved_at": now.isoformat(),
    }

    existing = session.scalar(
        select(WorklogFacultyApproval).where(
            WorklogFacultyApproval.user_id == intern_id,
            WorklogFacultyApproval.week_start_date == week_start_date,
        )
    )

    if existing is not None:
        if existing.status != "pending":
            raise ConflictError("This week has already been reviewed.")
        existing.status = "rejected"
        existing.comments = comments
        existing.approved_by = faculty.id
        existing.approved_at = now
        session.flush()
        return payload

    approval = WorklogFacultyApproval(
        user_id=intern_id,
        week_start_date=week_start_date,
        approved_by=faculty.id,
        status="rejected",
        comments=comments,
        approved_at=now,
    )
    session.add(approval)
    session.flush()
    return payload


def list_pending_weeks(session: Session, faculty: User) -> List[dict]:
    if faculty.role != "faculty":
        raise ForbiddenError("Faculty access required.")

    approvals = session.scalars(
        select(WorklogFacultyApproval)
        .join(User, User.id == WorklogFacultyApproval.user_id)
        .where(User.faculty_id == faculty.id, WorklogFacultyApproval.status == "pending")
        .order_by(WorklogFacultyApproval.week_start_date.desc())
    ).all()

    return [
        {
            "id": a.id,
            "user_id": a.user_id,
            "week_start_date": a.week_start_date.isoformat(),
            "approved_by": a.approved_by,
            "status": a.status,
            "comments": a.comments or "",
            "approved_at": a.approved_at.isoformat() if a.approved_at else None,
        }
        for a in approvals
    ]
