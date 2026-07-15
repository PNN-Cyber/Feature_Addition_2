from __future__ import annotations

from geoalchemy2.shape import from_shape
from shapely import Point
from sqlalchemy import select
from sqlalchemy.orm import Session

from internship_activity_tracker.application.access import require_admin
from internship_activity_tracker.application.exceptions import NotFoundError
from internship_activity_tracker.application.hackathon_service import _load_hackathon
from internship_activity_tracker.application.serializers import location_to_dict
from internship_activity_tracker.infrastructure.models import HackathonLocation, User


def upsert_location(
    session: Session,
    actor: User,
    hackathon_id: int,
    venue_name: str,
    longitude: float,
    latitude: float,
    address: str | None = None,
) -> dict:
    require_admin(actor)
    _load_hackathon(session, hackathon_id)

    point = from_shape(Point(longitude, latitude), srid=4326)

    loc = session.scalar(select(HackathonLocation).where(HackathonLocation.hackathon_id == hackathon_id))
    if loc is None:
        # pyrefly: ignore [bad-argument-type]
        loc = HackathonLocation(
            hackathon_id=hackathon_id,
            venue_name=venue_name,
            address=address,
            coordinates=point,
        )
        session.add(loc)
    else:
        loc.venue_name = venue_name
        loc.address = address
        # pyrefly: ignore [bad-argument-type]
        loc.coordinates = point
    session.flush()
    session.refresh(loc)
    return location_to_dict(loc)


def get_location(
    session: Session,
    actor: User,
    hackathon_id: int,
) -> dict:
    _load_hackathon(session, hackathon_id)
    loc = session.scalar(select(HackathonLocation).where(HackathonLocation.hackathon_id == hackathon_id))
    if loc is None:
        raise NotFoundError("Location not found for this hackathon.")
    return location_to_dict(loc)


def delete_location(
    session: Session,
    actor: User,
    hackathon_id: int,
) -> None:
    require_admin(actor)
    _load_hackathon(session, hackathon_id)
    loc = session.scalar(select(HackathonLocation).where(HackathonLocation.hackathon_id == hackathon_id))
    if loc is None:
        raise NotFoundError("Location not found for this hackathon.")
    session.delete(loc)
    session.flush()
