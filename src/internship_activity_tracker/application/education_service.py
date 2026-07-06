from __future__ import annotations

from sqlalchemy import select
from sqlalchemy.orm import Session

from internship_activity_tracker.application.exceptions import ForbiddenError, NotFoundError
from internship_activity_tracker.application.serializers import education_to_dict
from internship_activity_tracker.infrastructure.models import Education, User


def _get_education(session: Session, entry_id: int) -> Education:
    entry = session.get(Education, entry_id)
    if entry is None:
        raise NotFoundError("Education entry not found.")
    return entry


def list_education(session: Session, actor: User, user_id: int) -> list[dict]:
    if actor.role not in ("admin", "mentor") and actor.id != user_id:
        raise ForbiddenError("You do not have access to this user's education entries.")
    if actor.role == "mentor":
        target_user = session.get(User, user_id)
        if target_user is None:
            raise NotFoundError("User not found.")
        allowed = {assignment.batch_id for assignment in actor.mentor_batches}
        if target_user.batch_id not in allowed:
            raise ForbiddenError("You do not have access to this user.")
    entries = session.scalars(
        select(Education)
        .where(Education.user_id == user_id)
        .order_by(Education.start_date.desc())
    ).all()
    return [education_to_dict(e) for e in entries]


def create_education(session: Session, actor: User, user_id: int, payload: dict) -> dict:
    if actor.id != user_id:
        raise ForbiddenError("You can only add education to your own profile.")
    entry = Education(
        user_id=user_id,
        institution_name=payload["institution_name"],
        degree=payload.get("degree") or None,
        field_of_study=payload.get("field_of_study") or None,
        start_date=payload.get("start_date") or None,
        end_date=payload.get("end_date") or None,
        grade=payload.get("grade") or None,
        description=payload.get("description") or None,
    )
    session.add(entry)
    session.flush()
    return education_to_dict(entry)


def update_education(session: Session, actor: User, entry_id: int, payload: dict) -> dict:
    entry = _get_education(session, entry_id)
    if actor.id != entry.user_id:
        raise ForbiddenError("You can only update your own education entries.")
    if "institution_name" in payload:
        entry.institution_name = payload["institution_name"]
    if "degree" in payload:
        entry.degree = payload.get("degree") or None
    if "field_of_study" in payload:
        entry.field_of_study = payload.get("field_of_study") or None
    if "start_date" in payload:
        entry.start_date = payload.get("start_date") or None
    if "end_date" in payload:
        entry.end_date = payload.get("end_date") or None
    if "grade" in payload:
        entry.grade = payload.get("grade") or None
    if "description" in payload:
        entry.description = payload.get("description") or None
    session.flush()
    return education_to_dict(entry)


def delete_education(session: Session, actor: User, entry_id: int) -> None:
    entry = _get_education(session, entry_id)
    if actor.id != entry.user_id:
        raise ForbiddenError("You can only delete your own education entries.")
    session.delete(entry)
