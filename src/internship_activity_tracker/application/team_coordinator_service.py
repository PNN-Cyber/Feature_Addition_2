from __future__ import annotations

from datetime import datetime

from sqlalchemy import select
from sqlalchemy.orm import Session, selectinload

from internship_activity_tracker.application.access import require_admin
from internship_activity_tracker.application.exceptions import ConflictError, ForbiddenError, NotFoundError
from internship_activity_tracker.application.serializers import team_coordinator_to_dict
from internship_activity_tracker.infrastructure.models import Team, TeamCoordinator, User


def designate_team_coordinator(session: Session, actor: User, team_id: int, user_id: int) -> dict:
    require_admin(actor)

    team = session.get(Team, team_id)
    if not team:
        raise NotFoundError("Team not found.")

    user = session.get(User, user_id)
    if not user:
        raise NotFoundError("User not found.")

    if user.role != "intern":
        raise ForbiddenError("Only interns can be designated as Team Coordinators.")

    if user.team_id != team_id:
        raise ForbiddenError("The user does not belong to this team.")

    existing = session.scalar(
        select(TeamCoordinator)
        .options(
            selectinload(TeamCoordinator.user),
            selectinload(TeamCoordinator.team),
            selectinload(TeamCoordinator.assigner),
        )
        .where(
            TeamCoordinator.user_id == user_id,
            TeamCoordinator.team_id == team_id,
        )
    )

    if existing:
        if existing.revoked_at is None:
            raise ConflictError("User is already an active Team Coordinator for this team.")
        existing.revoked_at = None
        existing.assigned_at = datetime.utcnow()
        existing.assigned_by = actor.id
        coordinator = existing
    else:
        coordinator = TeamCoordinator(
            user_id=user_id,
            team_id=team_id,
            assigned_by=actor.id,
            assigned_at=datetime.utcnow(),
            revoked_at=None,
        )
        session.add(coordinator)

    previous = session.scalar(
        select(TeamCoordinator)
        .where(
            TeamCoordinator.team_id == team_id,
            TeamCoordinator.revoked_at.is_(None),
            TeamCoordinator.user_id != user_id,
        )
        .order_by(TeamCoordinator.id)
    )
    if previous is not None:
        previous.revoked_at = datetime.utcnow()

    session.flush()
    session.refresh(coordinator)
    return team_coordinator_to_dict(coordinator)


def revoke_team_coordinator(session: Session, actor: User, team_id: int, user_id: int) -> None:
    require_admin(actor)

    coordinator = session.scalar(
        select(TeamCoordinator).where(
            TeamCoordinator.user_id == user_id,
            TeamCoordinator.team_id == team_id,
            TeamCoordinator.revoked_at.is_(None),
        )
    )
    if not coordinator:
        raise NotFoundError("No active Team Coordinator designation found for this user in this team.")

    coordinator.revoked_at = datetime.utcnow()
    session.flush()


def list_team_coordinators(session: Session, actor: User, team_id: int, active_only: bool = True) -> list[dict]:
    require_admin(actor)

    query = (
        select(TeamCoordinator)
        .options(
            selectinload(TeamCoordinator.user),
            selectinload(TeamCoordinator.team),
            selectinload(TeamCoordinator.assigner),
        )
        .where(TeamCoordinator.team_id == team_id)
        .order_by(TeamCoordinator.id)
    )

    if active_only:
        query = query.where(TeamCoordinator.revoked_at.is_(None))

    results = session.scalars(query).all()
    return [team_coordinator_to_dict(coordinator) for coordinator in results]
