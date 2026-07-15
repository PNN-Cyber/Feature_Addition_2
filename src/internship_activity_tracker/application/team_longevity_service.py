from __future__ import annotations

from datetime import date
from typing import Any

from sqlalchemy import select
from sqlalchemy.orm import Session, selectinload

from internship_activity_tracker.infrastructure.models import Team


def _parse_date(value: str | None) -> date | None:
    if not value:
        return None
    return date.fromisoformat(value)


def _days_between(start: str | None, end: str | None) -> int:
    start_date = _parse_date(start)
    end_date = _parse_date(end) or date.today()

    if not start_date:
        return 0

    return max((end_date - start_date).days + 1, 0)


def build_team_longevity_row(team: Team) -> dict[str, Any]:
    memberships = team.memberships

    total_members = len(memberships)
    active_members = sum(1 for member in memberships if member.left_at is None)
    left_members = total_members - active_members

    return {
        "team_id": team.id,
        "team_name": team.name,
        "batch_id": team.batch_id,
        "start_date": team.start_date,
        "end_date": team.end_date,
        "is_active": team.end_date is None,
        "lifespan_days": _days_between(team.start_date, team.end_date),
        "total_members_joined": total_members,
        "active_members": active_members,
        "members_left": left_members,
    }


def get_team_longevity_for_batch(
    session: Session,
    batch_id: int,
) -> list[dict[str, Any]]:
    teams = session.scalars(
        select(Team)
        .options(selectinload(Team.memberships))
        .where(Team.batch_id == batch_id)
        .order_by(Team.start_date, Team.name)
    ).all()

    return [build_team_longevity_row(team) for team in teams]
