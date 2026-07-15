from __future__ import annotations

from sqlalchemy import select
from sqlalchemy.orm import Session

from internship_activity_tracker.application.access import require_admin
from internship_activity_tracker.application.exceptions import ConflictError, NotFoundError
from internship_activity_tracker.application.serializers import office_location_to_dict
from internship_activity_tracker.infrastructure.models import OfficeLocation, User


def get_office_location(session: Session, location_id: int) -> OfficeLocation:
    location = session.get(OfficeLocation, location_id)
    if location is None:
        raise NotFoundError("Office location not found.")
    return location


def list_office_locations(
    session: Session,
    actor: User,
    *,
    active_only: bool | None = None,
) -> list[dict]:
    query = select(OfficeLocation).order_by(OfficeLocation.name)
    if active_only:
        query = query.where(OfficeLocation.active.is_(True))
    elif actor.role != "admin":
        query = query.where(OfficeLocation.active.is_(True))

    rows = session.scalars(query).all()
    return [office_location_to_dict(row) for row in rows]


def create_office_location(
    session: Session,
    actor: User,
    *,
    name: str,
    address: str | None = None,
    city: str | None = None,
    state: str | None = None,
    is_remote: bool = False,
) -> dict:
    require_admin(actor)
    existing = session.scalar(select(OfficeLocation).where(OfficeLocation.name == name.strip()))
    if existing is not None:
        raise ConflictError("An office location with that name already exists.")
    location = OfficeLocation(
        name=name.strip(),
        address=address.strip() if address else None,
        city=city.strip() if city else None,
        state=state.strip() if state else None,
        is_remote=is_remote,
        active=True,
    )
    session.add(location)
    session.flush()
    return office_location_to_dict(location)


def update_office_location(
    session: Session,
    actor: User,
    location_id: int,
    *,
    name: str | None = None,
    address: str | None = None,
    city: str | None = None,
    state: str | None = None,
    is_remote: bool | None = None,
    active: bool | None = None,
) -> dict:
    require_admin(actor)
    location = get_office_location(session, location_id)
    if name is not None and name.strip() != location.name:
        existing = session.scalar(
            select(OfficeLocation).where(OfficeLocation.name == name.strip(), OfficeLocation.id != location.id)
        )
        if existing is not None:
            raise ConflictError("An office location with that name already exists.")
        location.name = name.strip()
    if address is not None:
        location.address = address.strip() if address else None
    if city is not None:
        location.city = city.strip() if city else None
    if state is not None:
        location.state = state.strip() if state else None
    if is_remote is not None:
        location.is_remote = is_remote
    if active is not None:
        location.active = active
    session.flush()
    return office_location_to_dict(location)


def deactivate_office_location(session: Session, actor: User, location_id: int) -> dict:
    require_admin(actor)
    location = get_office_location(session, location_id)
    location.active = False
    session.flush()
    return office_location_to_dict(location)
