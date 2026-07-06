"""Weekly mentor approval tier (issue: feat: weekly worklog approval by Swecha mentor).

Independent of the faculty approval tier in `worklog_faculty_approval_service.py` —
neither blocks the other. Mentor access is scoped via the existing
`mentor_batches` / `can_access_batch` mechanism (same as mentor groups and batch
access elsewhere in the app) rather than a direct per-intern assignment column.
"""

from __future__ import annotations

from datetime import date, datetime

from sqlalchemy import select
from sqlalchemy.orm import Session, selectinload

from internship_activity_tracker.application.access import can_access_batch, mentor_batch_ids
from internship_activity_tracker.application.exceptions import ConflictError, ForbiddenError, NotFoundError
from internship_activity_tracker.application.serializers import worklog_mentor_approval_to_dict
from internship_activity_tracker.application.worklog_common import is_week_fully_self_approved, normalize_week_start
from internship_activity_tracker.infrastructure.models import User, WorklogMentorApproval

_VALID_ACTIONS = {"approved", "rejected"}


def _require_mentor_or_admin(actor: User) -> None:
    if actor.role not in ("mentor", "admin"):
        raise ForbiddenError("Only mentors (or admins) can use this endpoint.")


def _get_intern_for_mentor(session: Session, actor: User, user_id: int) -> User:
    intern = session.get(User, user_id)
    if intern is None:
        raise NotFoundError("User not found.")
    if actor.role == "admin":
        return intern
    if intern.batch_id is None or not can_access_batch(session, actor, intern.batch_id):
        raise ForbiddenError("You do not have access to this user's batch.")
    return intern


def list_pending_weeks(session: Session, actor: User) -> list[dict]:
    """Mentor lists existing approval rows (any status) for interns in their accessible batches. Admins see all."""
    _require_mentor_or_admin(actor)
    query = (
        select(WorklogMentorApproval)
        .options(selectinload(WorklogMentorApproval.intern), selectinload(WorklogMentorApproval.mentor))
        .order_by(WorklogMentorApproval.week_start_date.desc())
    )
    if actor.role == "mentor":
        allowed = mentor_batch_ids(session, actor)
        if not allowed:
            return []
        query = query.join(User, User.id == WorklogMentorApproval.user_id).where(User.batch_id.in_(allowed))
    rows = session.scalars(query).all()
    return [worklog_mentor_approval_to_dict(row) for row in rows]


def review_week(
    session: Session,
    actor: User,
    user_id: int,
    week_start_date: date,
    action: str,
    comments: str | None = None,
) -> dict:
    """Mentor approves/rejects an intern's week. Blocked unless every daily entry is self-approved."""
    _require_mentor_or_admin(actor)
    if action not in _VALID_ACTIONS:
        raise ConflictError("action must be 'approved' or 'rejected'.")
    normalize_week_start(week_start_date)
    _get_intern_for_mentor(session, actor, user_id)

    if not is_week_fully_self_approved(session, user_id, week_start_date):
        raise ConflictError("This week cannot be reviewed until every daily entry is self-approved.")

    row = session.scalar(
        select(WorklogMentorApproval).where(
            WorklogMentorApproval.user_id == user_id,
            WorklogMentorApproval.week_start_date == week_start_date,
        )
    )
    if row is None:
        row = WorklogMentorApproval(user_id=user_id, week_start_date=week_start_date, approved_by=actor.id)
        session.add(row)

    row.status = action
    row.comments = (comments or "").strip() or None
    row.approved_by = actor.id
    row.approved_at = datetime.utcnow()
    session.flush()
    session.refresh(row)
    return worklog_mentor_approval_to_dict(row)
