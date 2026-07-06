from __future__ import annotations

from sqlalchemy import select
from sqlalchemy.orm import Session

from internship_activity_tracker.application.exceptions import ConflictError, ForbiddenError, NotFoundError
from internship_activity_tracker.application.serializers import experience_to_dict
from internship_activity_tracker.infrastructure.models import Experience, User


def _clean_optional(value: object) -> str | None:
    if value is None:
        return None
    return str(value).strip() or None


def _clean_required(payload: dict, field: str) -> str:
    value = str(payload.get(field) or "").strip()
    if not value:
        raise ConflictError(f"{field.replace('_', ' ').title()} is required.")
    return value


def _get_owned_experience(session: Session, actor: User, experience_id: int) -> Experience:
    experience = session.scalar(select(Experience).where(Experience.id == experience_id))
    if experience is None:
        raise NotFoundError("Experience not found.")
    if experience.user_id != actor.id:
        raise ForbiddenError("You can only manage your own experience.")
    return experience


def _ensure_can_view_user(actor: User, user: User) -> None:
    if actor.id == user.id or actor.role == "admin":
        return
    if actor.role == "mentor":
        allowed = {assignment.batch_id for assignment in actor.mentor_batches}
        if user.batch_id in allowed:
            return
    raise ForbiddenError("You do not have access to this user's experience.")


def list_my_experiences(session: Session, actor: User) -> list[dict]:
    return list_user_experiences(session, actor, actor.id)


def list_user_experiences(session: Session, actor: User, user_id: int) -> list[dict]:
    user = session.get(User, user_id)
    if user is None:
        raise NotFoundError("User not found.")
    _ensure_can_view_user(actor, user)
    experiences = session.scalars(
        select(Experience)
        .where(Experience.user_id == user_id)
        .order_by(Experience.start_date.desc().nullslast(), Experience.id.desc())
    ).all()
    return [experience_to_dict(experience) for experience in experiences]


def create_experience(session: Session, actor: User, payload: dict) -> dict:
    experience = Experience(
        user_id=actor.id,
        title=_clean_required(payload, "title"),
        organization=_clean_required(payload, "organization"),
        employment_type=_clean_optional(payload.get("employment_type")),
        location=_clean_optional(payload.get("location")),
        start_date=payload.get("start_date"),
        end_date=payload.get("end_date"),
        description=_clean_optional(payload.get("description")),
    )
    session.add(experience)
    session.flush()
    return experience_to_dict(experience)


def update_experience(session: Session, actor: User, experience_id: int, payload: dict) -> dict:
    experience = _get_owned_experience(session, actor, experience_id)
    if "title" in payload:
        experience.title = _clean_required(payload, "title")
    if "organization" in payload:
        experience.organization = _clean_required(payload, "organization")
    for field in ("employment_type", "location", "description"):
        if field in payload:
            setattr(experience, field, _clean_optional(payload.get(field)))
    for field in ("start_date", "end_date"):
        if field in payload:
            setattr(experience, field, payload.get(field))
    session.flush()
    return experience_to_dict(experience)


def delete_experience(session: Session, actor: User, experience_id: int) -> None:
    experience = _get_owned_experience(session, actor, experience_id)
    session.delete(experience)
    session.flush()
    session.commit()
