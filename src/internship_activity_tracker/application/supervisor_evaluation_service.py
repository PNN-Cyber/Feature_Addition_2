from __future__ import annotations

from datetime import date

from sqlalchemy import select
from sqlalchemy.orm import Session, selectinload

from internship_activity_tracker.application.access import can_access_batch, require_role
from internship_activity_tracker.application.exceptions import ConflictError, ForbiddenError, NotFoundError
from internship_activity_tracker.application.serializers import supervisor_evaluation_rating_to_dict
from internship_activity_tracker.infrastructure.models import (
    PARAMETER_LABELS,
    VALID_PARAMETER_KEYS,
    VALID_RATINGS,
    SupervisorEvaluationRating,
    User,
)


def _load_rating(session: Session, rating_id: int) -> SupervisorEvaluationRating:
    rating = session.scalar(
        select(SupervisorEvaluationRating)
        .options(
            selectinload(SupervisorEvaluationRating.intern),
            selectinload(SupervisorEvaluationRating.mentor),
            selectinload(SupervisorEvaluationRating.batch),
        )
        .where(SupervisorEvaluationRating.id == rating_id)
    )
    if rating is None:
        raise NotFoundError("Supervisor evaluation rating not found.")
    return rating


def upsert_rating(
    session: Session,
    actor: User,
    intern_id: int,
    batch_id: int,
    parameter_key: str,
    rating: str,
    note: str | None = None,
) -> dict:
    require_role(actor, "mentor", "admin")

    if parameter_key not in VALID_PARAMETER_KEYS:
        raise ConflictError(
            f"Invalid parameter_key '{parameter_key}'. Valid keys: {', '.join(sorted(VALID_PARAMETER_KEYS))}"
        )

    if rating not in VALID_RATINGS:
        raise ConflictError(f"Invalid rating '{rating}'. Valid ratings: {', '.join(sorted(VALID_RATINGS))}")

    if not can_access_batch(session, actor, batch_id):
        raise ForbiddenError("You do not have access to this batch.")

    intern = session.get(User, intern_id)
    if intern is None:
        raise NotFoundError("Intern not found.")

    existing = session.scalar(
        select(SupervisorEvaluationRating).where(
            SupervisorEvaluationRating.intern_id == intern_id,
            SupervisorEvaluationRating.parameter_key == parameter_key,
        )
    )

    today = date.today().isoformat()

    if existing is not None:
        existing.rating = rating
        existing.note = note
        existing.updated_at = today
        session.flush()
        result = _load_rating(session, existing.id)
    else:
        entry = SupervisorEvaluationRating(
            intern_id=intern_id,
            mentor_id=actor.id,
            batch_id=batch_id,
            parameter_key=parameter_key,
            rating=rating,
            note=note,
            created_at=today,
            updated_at=None,
        )
        session.add(entry)
        session.flush()
        result = _load_rating(session, entry.id)

    return supervisor_evaluation_rating_to_dict(result)


def get_ratings_for_intern(
    session: Session,
    actor: User,
    intern_id: int,
) -> list[dict]:
    intern = session.get(User, intern_id)
    if intern is None:
        raise NotFoundError("Intern not found.")

    if actor.role == "mentor":
        allowed = {assignment.batch_id for assignment in actor.mentor_batches}
        if intern.batch_id not in allowed:
            raise ForbiddenError("You do not have access to this intern.")
    elif actor.role == "intern" and actor.id != intern_id:
        raise ForbiddenError("You can only view your own evaluations.")

    rows = session.scalars(
        select(SupervisorEvaluationRating)
        .options(
            selectinload(SupervisorEvaluationRating.intern),
            selectinload(SupervisorEvaluationRating.mentor),
            selectinload(SupervisorEvaluationRating.batch),
        )
        .where(SupervisorEvaluationRating.intern_id == intern_id)
        .order_by(SupervisorEvaluationRating.parameter_key)
    ).all()

    return [supervisor_evaluation_rating_to_dict(r) for r in rows]


def delete_rating(
    session: Session,
    actor: User,
    rating_id: int,
) -> None:
    require_role(actor, "mentor", "admin")
    rating = _load_rating(session, rating_id)

    if actor.role == "mentor" and rating.mentor_id != actor.id:
        raise ForbiddenError("You can only delete your own ratings.")

    session.delete(rating)


def get_parameter_labels() -> dict[str, str]:
    return dict(PARAMETER_LABELS)
