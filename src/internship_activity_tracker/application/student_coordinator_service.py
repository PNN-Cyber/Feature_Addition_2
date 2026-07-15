from __future__ import annotations

from datetime import datetime

from sqlalchemy import select
from sqlalchemy.orm import Session, selectinload

from internship_activity_tracker.application.access import can_access_batch, require_admin
from internship_activity_tracker.application.exceptions import ConflictError, ForbiddenError, NotFoundError
from internship_activity_tracker.application.serializers import student_coordinator_to_dict
from internship_activity_tracker.infrastructure.models import Batch, StudentCoordinator, User


def designate_student_coordinator(session: Session, actor: User, batch_id: int, user_id: int) -> dict:
    require_admin(actor)

    batch = session.get(Batch, batch_id)
    if not batch:
        raise NotFoundError("Batch not found.")

    user = session.get(User, user_id)
    if not user:
        raise NotFoundError("User not found.")

    if user.role != "intern":
        raise ForbiddenError("Only interns can be designated as Student Coordinators.")

    if user.batch_id != batch_id:
        raise ForbiddenError("The user does not belong to this batch.")

    # Check for existing record
    existing = session.scalar(
        select(StudentCoordinator)
        .options(
            selectinload(StudentCoordinator.user),
            selectinload(StudentCoordinator.batch),
            selectinload(StudentCoordinator.assigner),
        )
        .where(
            StudentCoordinator.user_id == user_id,
            StudentCoordinator.batch_id == batch_id,
        )
    )

    if existing:
        if existing.revoked_at is None:
            raise ConflictError("User is already an active Student Coordinator for this batch.")
        # Reactivate the revoked designation
        existing.revoked_at = None
        existing.assigned_at = datetime.utcnow()
        existing.assigned_by = actor.id
        sc = existing
    else:
        sc = StudentCoordinator(
            user_id=user_id,
            batch_id=batch_id,
            assigned_by=actor.id,
            assigned_at=datetime.utcnow(),
            revoked_at=None,
        )
        session.add(sc)

    session.flush()
    # Refresh to load relationships
    session.refresh(sc)
    return student_coordinator_to_dict(sc)


def revoke_student_coordinator(session: Session, actor: User, batch_id: int, user_id: int) -> None:
    require_admin(actor)

    sc = session.scalar(
        select(StudentCoordinator).where(
            StudentCoordinator.user_id == user_id,
            StudentCoordinator.batch_id == batch_id,
            StudentCoordinator.revoked_at.is_(None),
        )
    )
    if not sc:
        raise NotFoundError("No active Student Coordinator designation found for this user in this batch.")

    sc.revoked_at = datetime.utcnow()
    session.flush()


def list_student_coordinators(session: Session, actor: User, batch_id: int, active_only: bool = True) -> list[dict]:
    if actor.role != "admin" and not can_access_batch(session, actor, batch_id):
        raise ForbiddenError("You do not have access to this batch's coordinators.")

    query = (
        select(StudentCoordinator)
        .options(
            selectinload(StudentCoordinator.user),
            selectinload(StudentCoordinator.batch),
            selectinload(StudentCoordinator.assigner),
        )
        .where(StudentCoordinator.batch_id == batch_id)
        .order_by(StudentCoordinator.id)
    )

    if active_only:
        query = query.where(StudentCoordinator.revoked_at.is_(None))

    results = session.scalars(query).all()
    return [student_coordinator_to_dict(sc) for sc in results]
