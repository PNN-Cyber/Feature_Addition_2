from __future__ import annotations

from datetime import datetime

from sqlalchemy import select
from sqlalchemy.orm import Session, selectinload

from internship_activity_tracker.application.access import can_access_batch, require_admin
from internship_activity_tracker.application.exceptions import ConflictError, ForbiddenError, NotFoundError
from internship_activity_tracker.application.serializers import departmental_coordinator_to_dict
from internship_activity_tracker.infrastructure.models import Batch, DepartmentalCoordinator, User


def designate_departmental_coordinator(session: Session, actor: User, batch_id: int, user_id: int) -> dict:
    """Designate a faculty member as Departmental Coordinator for a batch.

    Only an admin (Incharge) may call this. The target user must already have
    the ``mentor`` role (faculty). A previously revoked designation can be
    reactivated rather than creating a duplicate row.
    """
    require_admin(actor)

    batch = session.get(Batch, batch_id)
    if not batch:
        raise NotFoundError("Batch not found.")

    user = session.get(User, user_id)
    if not user:
        raise NotFoundError("User not found.")

    if user.role != "mentor":
        raise ForbiddenError("Only faculty (mentor) users can be designated as Departmental Coordinators.")

    # Check for an existing record (active or previously revoked)
    existing = session.scalar(
        select(DepartmentalCoordinator)
        .options(
            selectinload(DepartmentalCoordinator.user),
            selectinload(DepartmentalCoordinator.batch),
            selectinload(DepartmentalCoordinator.assigner),
        )
        .where(
            DepartmentalCoordinator.user_id == user_id,
            DepartmentalCoordinator.batch_id == batch_id,
        )
    )

    if existing:
        if existing.revoked_at is None:
            raise ConflictError("User is already an active Departmental Coordinator for this batch.")
        # Reactivate the revoked designation
        existing.revoked_at = None
        existing.assigned_at = datetime.utcnow()
        existing.assigned_by = actor.id
        dc = existing
    else:
        dc = DepartmentalCoordinator(
            user_id=user_id,
            batch_id=batch_id,
            assigned_by=actor.id,
            assigned_at=datetime.utcnow(),
            revoked_at=None,
        )
        session.add(dc)

    session.flush()
    session.refresh(dc)
    return departmental_coordinator_to_dict(dc)


def revoke_departmental_coordinator(session: Session, actor: User, batch_id: int, user_id: int) -> None:
    """Revoke an active Departmental Coordinator designation.

    Sets ``revoked_at`` instead of deleting the row so history is preserved.
    Only an admin (Incharge) may call this.
    """
    require_admin(actor)

    dc = session.scalar(
        select(DepartmentalCoordinator).where(
            DepartmentalCoordinator.user_id == user_id,
            DepartmentalCoordinator.batch_id == batch_id,
            DepartmentalCoordinator.revoked_at.is_(None),
        )
    )
    if not dc:
        raise NotFoundError("No active Departmental Coordinator designation found for this user in this batch.")

    dc.revoked_at = datetime.utcnow()
    session.flush()


def list_departmental_coordinators(
    session: Session, actor: User, batch_id: int, active_only: bool = True
) -> list[dict]:
    """List Departmental Coordinators for a batch.

    Accessible by admins and by mentors/interns who belong to the same batch.
    """
    if actor.role != "admin" and not can_access_batch(session, actor, batch_id):
        raise ForbiddenError("You do not have access to this batch's departmental coordinators.")

    query = (
        select(DepartmentalCoordinator)
        .options(
            selectinload(DepartmentalCoordinator.user),
            selectinload(DepartmentalCoordinator.batch),
            selectinload(DepartmentalCoordinator.assigner),
        )
        .where(DepartmentalCoordinator.batch_id == batch_id)
        .order_by(DepartmentalCoordinator.id)
    )

    if active_only:
        query = query.where(DepartmentalCoordinator.revoked_at.is_(None))

    results = session.scalars(query).all()
    return [departmental_coordinator_to_dict(dc) for dc in results]
