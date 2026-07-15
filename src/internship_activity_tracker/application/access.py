from __future__ import annotations

from sqlalchemy import select
from sqlalchemy.orm import Session

from internship_activity_tracker.application.exceptions import ForbiddenError
from internship_activity_tracker.infrastructure.models import DepartmentalCoordinator, MentorBatch, User

VALID_ROLES = {"intern", "mentor", "admin"}


def require_role(user: User, *roles: str) -> None:
    if user.role not in roles:
        raise ForbiddenError("You do not have permission to perform this action.")


def require_admin(user: User) -> None:
    require_role(user, "admin")


def mentor_batch_ids(session: Session, user: User) -> list[int]:
    if user.role != "mentor":
        return []
    rows = session.execute(select(MentorBatch.batch_id).where(MentorBatch.mentor_id == user.id)).all()
    return [row[0] for row in rows]


def departmental_coordinator_batch_ids(session: Session, user: User) -> list[int]:
    if user.role != "mentor":
        return []
    rows = session.execute(
        select(DepartmentalCoordinator.batch_id).where(
            DepartmentalCoordinator.user_id == user.id,
            DepartmentalCoordinator.revoked_at.is_(None),
        )
    ).all()
    return [row[0] for row in rows]


def mentor_visible_batch_ids(session: Session, user: User) -> list[int]:
    return sorted(set(mentor_batch_ids(session, user)) | set(departmental_coordinator_batch_ids(session, user)))


def can_access_batch(session: Session, user: User, batch_id: int) -> bool:
    if user.role == "admin":
        return True
    if user.role == "mentor":
        return batch_id in set(mentor_visible_batch_ids(session, user))
    return user.batch_id == batch_id
