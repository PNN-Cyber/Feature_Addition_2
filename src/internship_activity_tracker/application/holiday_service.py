# pyright: reportMissingImports=false, reportUnknownVariableType=false, reportUnknownMemberType=false, reportUnknownArgumentType=false, reportUnknownParameterType=false
from typing import Any, Dict, List

from sqlalchemy import select
from sqlalchemy.orm import Session

from internship_activity_tracker.application.access import require_admin
from internship_activity_tracker.application.exceptions import ConflictError, NotFoundError
from internship_activity_tracker.infrastructure.models import Holiday, User


def get_all_holidays(session: Session) -> List[Dict[str, Any]]:
    """Returns a list of all public holidays."""
    holidays = session.scalars(select(Holiday).order_by(Holiday.date)).all()
    return [{"id": h.id, "date": h.date, "name": h.name} for h in holidays]


def add_holiday(session: Session, actor: User, date: str, name: str) -> Dict[str, Any]:
    """Allows an admin to add a new holiday."""
    require_admin(actor)

    # Check if a holiday already exists on this date
    existing = session.scalar(select(Holiday).where(Holiday.date == date))
    if existing:
        raise ConflictError("A holiday already exists for this date.")

    holiday = Holiday(date=date, name=name)
    session.add(holiday)
    session.commit()
    session.refresh(holiday)

    return {"id": holiday.id, "date": holiday.date, "name": holiday.name}


def delete_holiday(session: Session, actor: User, holiday_id: int) -> None:
    """Allows an admin to remove a holiday."""
    require_admin(actor)

    holiday = session.scalar(select(Holiday).where(Holiday.id == holiday_id))
    if not holiday:
        raise NotFoundError("Holiday not found.")

    session.delete(holiday)
    session.commit()
