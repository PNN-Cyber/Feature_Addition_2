from __future__ import annotations

from sqlalchemy import select
from sqlalchemy.orm import Session

from internship_activity_tracker.application.access import require_admin
from internship_activity_tracker.application.exceptions import ConflictError, NotFoundError
from internship_activity_tracker.application.serializers import office_location_to_dict
from internship_activity_tracker.infrastructure.models import OfficeLocation, User


def list_office_locations(session: Session, *, include_inactive: bool = False) -> list[dict]:
    query = select(OfficeLocation).order_by(OfficeLocation.name)
    if not include_inactive:
        query = query.where(OfficeLocation.active.is_(True))
    rows = session.scalars(query).all()
    return [office_location_to_dict(row) for row in rows]


def get_office_location(session: Session, location_id: int) -> OfficeLocation:
    location = session.get(OfficeLocation, location_id)
    if location is None:
        raise NotFoundError("Office location not found.")
    return location


def create_office_location(
    session: Session,
    actor: User,
    *,
    name: str,
    address: str | None,
    city: str | None,
    state: str | None,
    is_remote: bool,
) -> dict:
    require_admin(actor)
    name = name.strip()
    if not name:
        raise ConflictError("Location name cannot be empty.")
    existing = session.scalar(select(OfficeLocation).where(OfficeLocation.name == name))
    if existing is not None:
        raise ConflictError("An office location with that name already exists.")
    location = OfficeLocation(
        name=name,
        address=address or None,
        city=city or None,
        state=state or None,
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
    name: str | None,
    address: str | None,
    city: str | None,
    state: str | None,
    is_remote: bool | None,
    active: bool | None,
) -> dict:
    require_admin(actor)
    location = get_office_location(session, location_id)

    if name is not None:
        name = name.strip()
        if not name:
            raise ConflictError("Location name cannot be empty.")
        if name != location.name:
            existing = session.scalar(
                select(OfficeLocation).where(OfficeLocation.name == name, OfficeLocation.id != location.id)
            )
            if existing is not None:
                raise ConflictError("An office location with that name already exists.")
            location.name = name

    if address is not None:
        location.address = address or None
    if city is not None:
        location.city = city or None
    if state is not None:
        location.state = state or None
    if is_remote is not None:
        location.is_remote = is_remote
    if active is not None:
        location.active = active

    session.flush()
    return office_location_to_dict(location)
