from __future__ import annotations

from datetime import datetime

from sqlalchemy import select
from sqlalchemy.orm import Session, selectinload

from internship_activity_tracker.application.access import require_admin
from internship_activity_tracker.application.exceptions import ConflictError, NotFoundError
from internship_activity_tracker.application.serializers import departmental_coordinator_to_dict
from internship_activity_tracker.infrastructure.models import Batch, DepartmentalCoordinator, User


def active_departmental_coordinator_batch_ids(session: Session, user: User) -> list[int]:
    if user.role != "mentor":
        return []
    rows = session.execute(
        select(DepartmentalCoordinator.batch_id).where(
            DepartmentalCoordinator.user_id == user.id,
            DepartmentalCoordinator.revoked_at.is_(None),
        )
    ).all()
    return [row[0] for row in rows]


def list_designations(session: Session, actor: User, *, include_revoked: bool = False) -> list[dict]:
    require_admin(actor)
    query = (
        select(DepartmentalCoordinator)
        .options(
            selectinload(DepartmentalCoordinator.user),
            selectinload(DepartmentalCoordinator.batch),
            selectinload(DepartmentalCoordinator.assigner),
        )
        .order_by(DepartmentalCoordinator.batch_id, DepartmentalCoordinator.user_id)
    )
    if not include_revoked:
        query = query.where(DepartmentalCoordinator.revoked_at.is_(None))
    rows = session.scalars(query).all()
    return [departmental_coordinator_to_dict(row) for row in rows]


def designate(session: Session, actor: User, user_id: int, batch_id: int) -> dict:
    require_admin(actor)
    user = session.get(User, user_id)
    batch = session.get(Batch, batch_id)
    if user is None or batch is None:
        raise NotFoundError("User or batch not found.")
    if user.role != "mentor":
        raise ConflictError("Departmental Coordinator must be a mentor/faculty user.")

    designation = session.scalar(
        select(DepartmentalCoordinator).where(
            DepartmentalCoordinator.user_id == user_id,
            DepartmentalCoordinator.batch_id == batch_id,
        )
    )
    if designation is not None:
        raise ConflictError("That user already has Departmental Coordinator history for the batch.")

    designation = DepartmentalCoordinator(
        user_id=user_id,
        batch_id=batch_id,
        assigned_by=actor.id,
        assigned_at=datetime.utcnow(),
    )
    session.add(designation)

    session.flush()
    session.refresh(designation)
    return departmental_coordinator_to_dict(designation)


def revoke(session: Session, actor: User, user_id: int, batch_id: int) -> dict:
    require_admin(actor)
    designation = session.scalar(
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
    if designation is None:
        raise NotFoundError("Departmental Coordinator designation not found.")
    if designation.revoked_at is None:
        designation.revoked_at = datetime.utcnow()
        session.flush()
        session.refresh(designation)
    return departmental_coordinator_to_dict(designation)
