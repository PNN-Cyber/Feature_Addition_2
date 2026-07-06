"""Weekly faculty approval tier (issue: feat: weekly worklog approval by assigned faculty)."""

from __future__ import annotations

from datetime import date, datetime

from sqlalchemy import select
from sqlalchemy.orm import Session, selectinload

from internship_activity_tracker.application.exceptions import ConflictError, ForbiddenError, NotFoundError
from internship_activity_tracker.application.serializers import worklog_faculty_approval_to_dict
from internship_activity_tracker.application.worklog_common import is_week_fully_self_approved, normalize_week_start
from internship_activity_tracker.infrastructure.models import User, WorklogFacultyApproval

_VALID_ACTIONS = {"approved", "rejected"}


def _require_faculty_or_admin(actor: User) -> None:
    if actor.role not in ("faculty", "admin"):
        raise ForbiddenError("Only faculty members (or admins) can use this endpoint.")


def _get_intern_for_faculty(actor: User, user_id: int, session: Session) -> User:
    intern = session.get(User, user_id)
    if intern is None:
        raise NotFoundError("User not found.")
    if actor.role != "admin" and intern.faculty_id != actor.id:
        raise ForbiddenError("You are not the assigned faculty for this user.")
    return intern


def list_pending_weeks(session: Session, actor: User) -> list[dict]:
    """Faculty lists existing approval rows (any status) for interns assigned to them. Admins see all."""
    _require_faculty_or_admin(actor)
    query = (
        select(WorklogFacultyApproval)
        .options(selectinload(WorklogFacultyApproval.intern), selectinload(WorklogFacultyApproval.faculty))
        .order_by(WorklogFacultyApproval.week_start_date.desc())
    )
    if actor.role == "faculty":
        query = query.join(User, User.id == WorklogFacultyApproval.user_id).where(User.faculty_id == actor.id)
    rows = session.scalars(query).all()
    return [worklog_faculty_approval_to_dict(row) for row in rows]


def review_week(
    session: Session,
    actor: User,
    user_id: int,
    week_start_date: date,
    action: str,
    comments: str | None = None,
) -> dict:
    """Faculty approves/rejects an intern's week. Blocked unless every daily entry is self-approved."""
    _require_faculty_or_admin(actor)
    if action not in _VALID_ACTIONS:
        raise ConflictError("action must be 'approved' or 'rejected'.")
    normalize_week_start(week_start_date)
    _get_intern_for_faculty(actor, user_id, session)

    if not is_week_fully_self_approved(session, user_id, week_start_date):
        raise ConflictError("This week cannot be reviewed until every daily entry is self-approved.")

    row = session.scalar(
        select(WorklogFacultyApproval).where(
            WorklogFacultyApproval.user_id == user_id,
            WorklogFacultyApproval.week_start_date == week_start_date,
        )
    )
    if row is None:
        row = WorklogFacultyApproval(user_id=user_id, week_start_date=week_start_date, approved_by=actor.id)
        session.add(row)

    row.status = action
    row.comments = (comments or "").strip() or None
    row.approved_by = actor.id
    row.approved_at = datetime.utcnow()
    session.flush()
    session.refresh(row)
    return worklog_faculty_approval_to_dict(row)
