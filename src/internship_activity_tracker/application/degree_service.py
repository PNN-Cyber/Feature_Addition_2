from __future__ import annotations

from sqlalchemy import select
from sqlalchemy.orm import Session

from internship_activity_tracker.application.access import require_admin
from internship_activity_tracker.application.exceptions import ConflictError, NotFoundError
from internship_activity_tracker.application.serializers import degree_to_dict
from internship_activity_tracker.infrastructure.models import Degree, User


def list_degrees(session: Session, active: bool | None = None) -> list[dict]:
    query = select(Degree).order_by(Degree.name)
    if active is not None:
        query = query.where(Degree.active == active)
    rows = session.scalars(query).all()
    return [degree_to_dict(row) for row in rows]


def create_degree(session: Session, actor: User, *, name: str, level: str | None, active: bool = True) -> dict:
    require_admin(actor)
    clean_name = name.strip()
    if not clean_name:
        raise ConflictError("Degree name cannot be empty.")
    existing = session.scalar(select(Degree).where(Degree.name == clean_name))
    if existing is not None:
        raise ConflictError("A degree with that name already exists.")
    degree = Degree(name=clean_name, level=(level or "").strip() or None, active=active)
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
    degree = session.get(Degree, degree_id)
    if degree is None:
        raise NotFoundError("Degree not found.")
    if name is not None:
        clean_name = name.strip()
        if not clean_name:
            raise ConflictError("Degree name cannot be empty.")
        existing = session.scalar(select(Degree).where(Degree.name == clean_name, Degree.id != degree.id))
        if existing is not None:
            raise ConflictError("A degree with that name already exists.")
        degree.name = clean_name
    if level is not None:
        degree.level = level.strip() or None
    if active is not None:
        degree.active = active
    session.flush()
    return degree_to_dict(degree)


def delete_degree(session: Session, actor: User, degree_id: int) -> None:
    require_admin(actor)
    degree = session.get(Degree, degree_id)
    if degree is None:
        raise NotFoundError("Degree not found.")
    assigned_user = session.scalar(select(User).where(User.degree_id == degree_id))
    if assigned_user is not None:
        raise ConflictError("Degree cannot be deleted while users are assigned to it.")
    session.delete(degree)
    session.flush()
