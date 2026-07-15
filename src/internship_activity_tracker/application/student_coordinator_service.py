from __future__ import annotations

from datetime import datetime

from sqlalchemy import func, select
from sqlalchemy.orm import Session, selectinload

from internship_activity_tracker.application.access import require_admin
from internship_activity_tracker.application.exceptions import ConflictError, ForbiddenError, NotFoundError
from internship_activity_tracker.application.serializers import student_coordinator_to_dict
from internship_activity_tracker.infrastructure.models import Batch, StudentCoordinator, Team, User


def _now() -> datetime:
    return datetime.utcnow()


def _get_batch(session: Session, batch_id: int) -> Batch:
    batch = session.get(Batch, batch_id)
    if batch is None:
        raise NotFoundError("Batch not found.")
    return batch


def _get_user(session: Session, user_id: int) -> User:
    user = session.get(User, user_id)
    if user is None:
        raise NotFoundError("User not found.")
    return user


def _designation_query():
    return select(StudentCoordinator).options(
        selectinload(StudentCoordinator.user),
        selectinload(StudentCoordinator.batch),
        selectinload(StudentCoordinator.assigner),
    )


def is_active_student_coordinator(session: Session, user: User, batch_id: int | None = None) -> bool:
    if user.role != "intern":
        return False
    selected_batch_id = batch_id if batch_id is not None else user.batch_id
    if selected_batch_id is None:
        return False
    return (
        session.scalar(
            select(StudentCoordinator.id).where(
                StudentCoordinator.user_id == user.id,
                StudentCoordinator.batch_id == selected_batch_id,
                StudentCoordinator.revoked_at.is_(None),
            )
        )
        is not None
    )


def list_designations(
    session: Session,
    actor: User,
    *,
    batch_id: int | None = None,
    active_only: bool = False,
) -> list[dict]:
    require_admin(actor)
    query = _designation_query().order_by(StudentCoordinator.batch_id, StudentCoordinator.user_id)
    if batch_id is not None:
        query = query.where(StudentCoordinator.batch_id == batch_id)
    if active_only:
        query = query.where(StudentCoordinator.revoked_at.is_(None))
    rows = session.scalars(query).all()
    return [student_coordinator_to_dict(row) for row in rows]


def assign_coordinator(session: Session, actor: User, *, user_id: int, batch_id: int) -> dict:
    require_admin(actor)
    user = _get_user(session, user_id)
    _get_batch(session, batch_id)
    if user.role != "intern":
        raise ConflictError("Only interns can be designated as Student Coordinators.")
    if user.batch_id != batch_id:
        raise ConflictError("Student Coordinator must belong to the selected batch.")

    designation = session.scalar(
        _designation_query().where(StudentCoordinator.user_id == user_id, StudentCoordinator.batch_id == batch_id)
    )
    now = _now()
    if designation is None:
        designation = StudentCoordinator(
            user_id=user_id,
            batch_id=batch_id,
            assigned_by=actor.id,
            assigned_at=now,
            revoked_at=None,
        )
        session.add(designation)
    elif designation.revoked_at is None:
        raise ConflictError("That intern is already an active Student Coordinator for this batch.")
    else:
        designation.assigned_by = actor.id
        designation.assigned_at = now
        designation.revoked_at = None
    session.flush()
    session.refresh(designation)
    return student_coordinator_to_dict(designation)


def revoke_coordinator(session: Session, actor: User, *, user_id: int, batch_id: int) -> dict:
    require_admin(actor)
    designation = session.scalar(
        _designation_query().where(
            StudentCoordinator.user_id == user_id,
            StudentCoordinator.batch_id == batch_id,
        )
    )
    if designation is None:
        raise NotFoundError("Student Coordinator designation not found.")
    if designation.revoked_at is not None:
        raise ConflictError("Student Coordinator designation is already revoked.")
    designation.revoked_at = _now()
    session.flush()
    return student_coordinator_to_dict(designation)


def get_my_designations(session: Session, actor: User) -> list[dict]:
    rows = session.scalars(
        _designation_query()
        .where(StudentCoordinator.user_id == actor.id)
        .order_by(StudentCoordinator.batch_id, StudentCoordinator.assigned_at.desc())
    ).all()
    return [student_coordinator_to_dict(row) for row in rows]


def get_my_batch_summary(session: Session, actor: User, *, batch_id: int | None = None) -> dict:
    selected_batch_id = batch_id if batch_id is not None else actor.batch_id
    if selected_batch_id is None:
        raise ConflictError("You must be assigned to a batch to view coordinator summary.")
    if not is_active_student_coordinator(session, actor, selected_batch_id):
        raise ForbiddenError("Active Student Coordinator designation required for this batch.")

    batch = _get_batch(session, selected_batch_id)
    interns = session.scalars(
        select(User)
        .where(User.batch_id == selected_batch_id, User.role == "intern")
        .order_by(User.name)
    ).all()
    team_count = session.scalar(select(func.count(Team.id)).where(Team.batch_id == selected_batch_id)) or 0
    active_coordinator_count = (
        session.scalar(
            select(func.count(StudentCoordinator.id)).where(
                StudentCoordinator.batch_id == selected_batch_id,
                StudentCoordinator.revoked_at.is_(None),
            )
        )
        or 0
    )

    total = len(interns)
    gitlab_complete = sum(1 for user in interns if user.gitlab_username)
    global_profile_complete = sum(1 for user in interns if user.global_username or user.global_email)
    joining_date_complete = sum(1 for user in interns if user.date_of_joining)
    team_assigned = sum(1 for user in interns if user.team_id is not None)

    return {
        "batch_id": batch.id,
        "batch_name": batch.name,
        "summary": {
            "intern_count": total,
            "team_count": int(team_count),
            "active_student_coordinator_count": int(active_coordinator_count),
        },
        "onboarding": {
            "gitlab_profile_completed": gitlab_complete,
            "gitlab_profile_pending": total - gitlab_complete,
            "global_profile_completed": global_profile_complete,
            "global_profile_pending": total - global_profile_complete,
            "joining_date_completed": joining_date_complete,
            "joining_date_pending": total - joining_date_complete,
            "team_assigned": team_assigned,
            "team_unassigned": total - team_assigned,
        },
    }
