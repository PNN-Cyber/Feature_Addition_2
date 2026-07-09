from sqlalchemy import select
from sqlalchemy.orm import Session

from internship_activity_tracker.application.exceptions import ForbiddenError, NotFoundError
from internship_activity_tracker.infrastructure.models import Education, User


def _education_to_dict(entry: Education) -> dict:
    return {
        "id": entry.id,
        "user_id": entry.user_id,
        "institution_name": entry.institution_name,
        "degree": entry.degree,
        "field_of_study": entry.field_of_study,
        "start_date": entry.start_date,
        "end_date": entry.end_date,
        "grade": entry.grade,
        "description": entry.description,
    }


def list_my_education(session: Session, actor: User) -> list[dict]:
    rows = session.scalars(
        select(Education)
        .where(Education.user_id == actor.id)
        .order_by(Education.start_date.desc(), Education.id.desc())
    ).all()
    return [_education_to_dict(row) for row in rows]


def list_user_education(session: Session, actor: User, user_id: int) -> list[dict]:
    if actor.role == "intern" and actor.id != user_id:
        raise ForbiddenError("Interns can only view their own education entries.")

    rows = session.scalars(
        select(Education)
        .where(Education.user_id == user_id)
        .order_by(Education.start_date.desc(), Education.id.desc())
    ).all()
    return [_education_to_dict(row) for row in rows]


def create_my_education(session: Session, actor: User, payload: dict) -> dict:
    entry = Education(user_id=actor.id, **payload)
    session.add(entry)
    session.commit()
    session.refresh(entry)
    return _education_to_dict(entry)


def update_my_education(session: Session, actor: User, education_id: int, payload: dict) -> dict:
    entry = session.scalar(
        select(Education).where(
            Education.id == education_id,
            Education.user_id == actor.id,
        )
    )
    if entry is None:
        raise NotFoundError("Education entry not found.")

    for key, value in payload.items():
        setattr(entry, key, value)

    session.commit()
    session.refresh(entry)
    return _education_to_dict(entry)


def delete_my_education(session: Session, actor: User, education_id: int) -> None:
    entry = session.scalar(
        select(Education).where(
            Education.id == education_id,
            Education.user_id == actor.id,
        )
    )
    if entry is None:
        raise NotFoundError("Education entry not found.")

    session.delete(entry)
    session.commit()