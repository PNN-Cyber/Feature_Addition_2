from __future__ import annotations

from sqlalchemy import select
from sqlalchemy.orm import Session

from internship_activity_tracker.application.access import require_admin
from internship_activity_tracker.application.exceptions import ConflictError, NotFoundError
from internship_activity_tracker.application.serializers import degree_to_dict
from internship_activity_tracker.infrastructure.models import Degree, User


def list_degrees(session: Session, *, include_inactive: bool = False) -> list[dict]:
    query = select(Degree).order_by(Degree.name)
    if not include_inactive:
        query = query.where(Degree.active.is_(True))
    rows = session.scalars(query).all()
    return [degree_to_dict(row) for row in rows]


def get_degree(session: Session, degree_id: int) -> Degree:
    degree = session.get(Degree, degree_id)
    if degree is None:
        raise NotFoundError("Degree not found.")
    return degree


def create_degree(session: Session, actor: User, *, name: str, level: str | None) -> dict:
    require_admin(actor)
    name = name.strip()
    if not name:
        raise ConflictError("Degree name cannot be empty.")
    existing = session.scalar(select(Degree).where(Degree.name == name))
    if existing is not None:
        raise ConflictError("A degree with that name already exists.")
    degree = Degree(name=name, level=(level or None), active=True)
    session.add(degree)
    session.flush()
    return degree_to_dict(degree)


def update_degree(
    session: Session,
    actor: User,
    degree_id: int,
    *,
    name: str | None,
    level: str | None,
    active: bool | None,
) -> dict:
    require_admin(actor)
    degree = get_degree(session, degree_id)

    if name is not None:
        name = name.strip()
        if not name:
            raise ConflictError("Degree name cannot be empty.")
        if name != degree.name:
            existing = session.scalar(select(Degree).where(Degree.name == name, Degree.id != degree.id))
            if existing is not None:
                raise ConflictError("A degree with that name already exists.")
            degree.name = name

    if level is not None:
        degree.level = level or None

    if active is not None:
        degree.active = active

    session.flush()
    return degree_to_dict(degree)
