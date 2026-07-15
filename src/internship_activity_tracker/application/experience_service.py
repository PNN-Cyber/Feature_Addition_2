from sqlalchemy.orm import Session

from internship_activity_tracker.application.exceptions import ForbiddenError, NotFoundError
from internship_activity_tracker.application.serializers import experience_to_dict
from internship_activity_tracker.infrastructure.models import Experience


def get_experience(session: Session, experience_id: int) -> Experience:
    exp = session.get(Experience, experience_id)
    if not exp:
        raise NotFoundError("Experience entry not found.")
    return exp


def create_experience(session: Session, user_id: int, payload: dict) -> dict:
    exp = Experience(
        user_id=user_id,
        title=payload["title"],
        organization=payload["organization"],
        employment_type=payload.get("employment_type") or "",
        location=payload.get("location") or "",
        start_date=payload["start_date"],
        end_date=payload.get("end_date"),
        description=payload.get("description") or "",
    )
    session.add(exp)
    session.flush()
    return experience_to_dict(exp)


def update_experience(session: Session, user_id: int, experience_id: int, payload: dict) -> dict:
    exp = get_experience(session, experience_id)
    if exp.user_id != user_id:
        raise ForbiddenError("You cannot modify this experience entry.")

    if "title" in payload:
        exp.title = payload["title"]
    if "organization" in payload:
        exp.organization = payload["organization"]
    if "employment_type" in payload:
        exp.employment_type = payload["employment_type"] or ""
    if "location" in payload:
        exp.location = payload["location"] or ""
    if "start_date" in payload:
        exp.start_date = payload["start_date"]
    if "end_date" in payload:
        exp.end_date = payload["end_date"]
    if "description" in payload:
        exp.description = payload["description"] or ""

    session.flush()
    return experience_to_dict(exp)


def delete_experience(session: Session, user_id: int, experience_id: int) -> None:
    exp = get_experience(session, experience_id)
    if exp.user_id != user_id:
        raise ForbiddenError("You cannot delete this experience entry.")
    session.delete(exp)
    session.flush()
