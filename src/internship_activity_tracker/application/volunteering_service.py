from __future__ import annotations

from sqlalchemy import select
from sqlalchemy.orm import Session

# pyrefly: ignore [missing-import]
from app.schemas.volunteering import VolunteeringCreate, VolunteeringUpdate
from internship_activity_tracker.application.exceptions import ForbiddenError, NotFoundError
from internship_activity_tracker.infrastructure.models import Volunteering


def create_volunteering(session: Session, user_id: int, payload: VolunteeringCreate) -> Volunteering:
    """Creates a new volunteering entry for the given user."""
    entry = Volunteering(user_id=user_id, **payload.model_dump())
    session.add(entry)
    session.commit()
    session.refresh(entry)
    return entry


def update_volunteering(session: Session, user_id: int, entry_id: int, payload: VolunteeringUpdate) -> Volunteering:
    """Updates an existing volunteering entry, ensuring the user owns it."""
    entry = session.scalar(select(Volunteering).where(Volunteering.id == entry_id))

    if not entry:
        raise NotFoundError("Volunteering entry not found.")

    if entry.user_id != user_id:
        raise ForbiddenError("You do not have permission to modify this entry.")

    update_data = payload.model_dump(exclude_unset=True)
    for key, value in update_data.items():
        setattr(entry, key, value)

    session.commit()
    session.refresh(entry)
    return entry


def delete_volunteering(session: Session, user_id: int, entry_id: int) -> None:
    """Deletes a volunteering entry, ensuring the user owns it."""
    entry = session.scalar(select(Volunteering).where(Volunteering.id == entry_id))

    if not entry:
        raise NotFoundError("Volunteering entry not found.")

    if entry.user_id != user_id:
        raise ForbiddenError("You do not have permission to delete this entry.")

    session.delete(entry)
    session.commit()
