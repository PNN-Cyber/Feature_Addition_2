from __future__ import annotations

from datetime import date

from sqlalchemy import nulls_last, select
from sqlalchemy.orm import Session

from internship_activity_tracker.application.access import can_access_batch
from internship_activity_tracker.application.exceptions import ConflictError, ForbiddenError, NotFoundError
from internship_activity_tracker.application.serializers import volunteering_to_dict
from internship_activity_tracker.infrastructure.models import User, Volunteering


_OPTIONAL_TEXT_FIELDS = ("role", "cause", "description")


def _clean_optional(value: str | None) -> str | None:
    if value is None:
        return None
    value = value.strip()
    return value or None


def _validate_dates(start_date: date | None, end_date: date | None) -> None:
    if start_date is not None and end_date is not None and start_date > end_date:
        raise ConflictError("start_date must be before or equal to end_date.")


def _validate_text_lengths(data: dict) -> None:
    organization = str(data.get("organization") or "").strip()
    if not organization:
        raise ConflictError("Organization is required.")
    if len(organization) > 255:
        raise ConflictError("Organization cannot exceed 255 characters.")
    data["organization"] = organization

    for field in ("role", "cause"):
        value = _clean_optional(data.get(field))
        if value is not None and len(value) > 255:
            raise ConflictError(f"{field} cannot exceed 255 characters.")
        data[field] = value

    if "description" in data:
        data["description"] = _clean_optional(data.get("description"))


def _validate_organization(value: str | None) -> str:
    organization = str(value or "").strip()
    if not organization:
        raise ConflictError("Organization is required.")
    if len(organization) > 255:
        raise ConflictError("Organization cannot exceed 255 characters.")
    return organization


def _validate_optional_255(field: str, value: str | None) -> str | None:
    value = _clean_optional(value)
    if value is not None and len(value) > 255:
        raise ConflictError(f"{field} cannot exceed 255 characters.")
    return value


def _ordered_query(user_id: int):
    return (
        select(Volunteering)
        .where(Volunteering.user_id == user_id)
        .order_by(nulls_last(Volunteering.start_date.desc()), Volunteering.id.desc())
    )


def _load_owned_entry(session: Session, actor: User, volunteering_id: int) -> Volunteering:
    entry = session.scalar(
        select(Volunteering).where(Volunteering.id == volunteering_id, Volunteering.user_id == actor.id)
    )
    if entry is None:
        raise NotFoundError("Volunteering entry not found.")
    return entry


def _require_intern(actor: User) -> None:
    if actor.role != "intern":
        raise ForbiddenError("Only interns can manage volunteering entries.")


def _require_profile_view_access(session: Session, actor: User, target: User) -> None:
    if actor.id == target.id or actor.role == "admin":
        return
    if actor.role == "mentor" and target.batch_id is not None and can_access_batch(session, actor, target.batch_id):
        return
    raise ForbiddenError("You do not have permission to view this profile.")


def create_volunteering(session: Session, actor: User, data: dict) -> dict:
    _require_intern(actor)
    payload = dict(data)
    _validate_text_lengths(payload)
    _validate_dates(payload.get("start_date"), payload.get("end_date"))

    entry = Volunteering(
        user_id=actor.id,
        organization=payload["organization"],
        role=payload.get("role"),
        cause=payload.get("cause"),
        start_date=payload.get("start_date"),
        end_date=payload.get("end_date"),
        description=payload.get("description"),
    )
    session.add(entry)
    session.flush()
    return volunteering_to_dict(entry)


def list_my_volunteering(session: Session, actor: User) -> list[dict]:
    entries = session.scalars(_ordered_query(actor.id)).all()
    return [volunteering_to_dict(entry) for entry in entries]


def get_my_volunteering(session: Session, actor: User, volunteering_id: int) -> dict:
    return volunteering_to_dict(_load_owned_entry(session, actor, volunteering_id))


def update_volunteering(session: Session, actor: User, volunteering_id: int, data: dict) -> dict:
    _require_intern(actor)
    entry = _load_owned_entry(session, actor, volunteering_id)
    payload = dict(data)

    if "organization" in payload:
        entry.organization = _validate_organization(payload["organization"])
    for field in _OPTIONAL_TEXT_FIELDS:
        if field in payload:
            payload[field] = _clean_optional(payload[field])
    for field in ("role", "cause"):
        if field in payload:
            payload[field] = _validate_optional_255(field, payload[field])

    start_date = payload.get("start_date", entry.start_date)
    end_date = payload.get("end_date", entry.end_date)
    _validate_dates(start_date, end_date)

    for field in ("role", "cause", "start_date", "end_date", "description"):
        if field in payload:
            setattr(entry, field, payload[field])

    session.flush()
    return volunteering_to_dict(entry)


def delete_volunteering(session: Session, actor: User, volunteering_id: int) -> None:
    _require_intern(actor)
    entry = _load_owned_entry(session, actor, volunteering_id)
    session.delete(entry)


def list_user_volunteering(session: Session, actor: User, user_id: int) -> list[dict]:
    target = session.get(User, user_id)
    if target is None:
        raise NotFoundError("User not found.")
    _require_profile_view_access(session, actor, target)
    entries = session.scalars(_ordered_query(target.id)).all()
    return [volunteering_to_dict(entry) for entry in entries]
