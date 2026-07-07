from __future__ import annotations

from dataclasses import dataclass
from datetime import UTC, datetime

from sqlalchemy import select
from sqlalchemy.orm import Session, selectinload

from internship_activity_tracker.application.exceptions import ForbiddenError, NotFoundError, ValidationError
from internship_activity_tracker.application.serializers import supervisor_evaluation_rating_to_dict
from internship_activity_tracker.infrastructure.models import MentorBatch, SupervisorEvaluationRating, User

RATING_SCALE = ("needs_improvement", "satisfactory", "good", "excellent")


@dataclass(frozen=True)
class SupervisorEvaluationParameter:
    key: str
    label: str
    description: str
    supporting_signals: tuple[str, ...] = ()


SUPERVISOR_EVALUATION_PARAMETERS = (
    SupervisorEvaluationParameter(
        key="accepts_responsibility",
        label="Accepts responsibility",
        description="Owns outcomes, including mistakes, without deflecting.",
        # TODO: Attach live signal values when standup transparency, self-assigned issue,
        # and intern-introduced bug time-to-fix metrics are available through a shared signal service.
        supporting_signals=(
            "Standup transparency",
            "Self-assigned issues",
            "Time-to-fix for bugs introduced by the intern",
        ),
    ),
)

VALID_PARAMETER_KEYS = {parameter.key for parameter in SUPERVISOR_EVALUATION_PARAMETERS}
VALID_RATINGS = set(RATING_SCALE)


def list_parameters() -> list[dict]:
    return [
        {
            "parameter_key": parameter.key,
            "label": parameter.label,
            "description": parameter.description,
            "rating_scale": list(RATING_SCALE),
            "supporting_signals": [{"label": signal, "available": False} for signal in parameter.supporting_signals],
        }
        for parameter in SUPERVISOR_EVALUATION_PARAMETERS
    ]


def validate_parameter_key(parameter_key: str) -> str:
    key = parameter_key.strip()
    if key not in VALID_PARAMETER_KEYS:
        raise ValidationError(f"Invalid supervisor evaluation parameter_key: {parameter_key}.")
    return key


def validate_rating(rating: str) -> str:
    value = rating.strip()
    if value not in VALID_RATINGS:
        raise ValidationError(f"Invalid supervisor evaluation rating: {rating}.")
    return value


def _mentor_batch_ids(session: Session, mentor: User) -> set[int]:
    rows = session.execute(select(MentorBatch.batch_id).where(MentorBatch.mentor_id == mentor.id)).all()
    return {row[0] for row in rows}


def _can_view_intern(session: Session, actor: User, intern: User) -> bool:
    if actor.role == "admin":
        return True
    if actor.role == "intern":
        return actor.id == intern.id
    if actor.role == "mentor" and intern.batch_id is not None:
        return intern.batch_id in _mentor_batch_ids(session, actor)
    return False


def _can_submit_for_intern(session: Session, actor: User, intern: User) -> bool:
    if actor.role != "mentor" or intern.batch_id is None:
        return False
    return intern.batch_id in _mentor_batch_ids(session, actor)


def _get_intern(session: Session, intern_id: int) -> User:
    intern = session.get(User, intern_id)
    if intern is None:
        raise NotFoundError(f"Intern {intern_id} not found.")
    if intern.role != "intern":
        raise ValidationError("Supervisor evaluation ratings can only be recorded for interns.")
    return intern


def submit_rating(
    session: Session,
    actor: User,
    *,
    intern_id: int,
    parameter_key: str,
    rating: str,
) -> dict:
    intern = _get_intern(session, intern_id)
    key = validate_parameter_key(parameter_key)
    value = validate_rating(rating)
    if not _can_submit_for_intern(session, actor, intern):
        raise ForbiddenError("Only mentors assigned to the intern's batch can submit supervisor evaluation ratings.")

    existing = session.scalar(
        select(SupervisorEvaluationRating).where(
            SupervisorEvaluationRating.intern_id == intern.id,
            SupervisorEvaluationRating.mentor_id == actor.id,
            SupervisorEvaluationRating.batch_id == intern.batch_id,
            SupervisorEvaluationRating.parameter_key == key,
        )
    )
    now = datetime.now(UTC)
    if existing is None:
        existing = SupervisorEvaluationRating(
            intern_id=intern.id,
            mentor_id=actor.id,
            batch_id=intern.batch_id,
            parameter_key=key,
            rating=value,
            created_at=now,
            updated_at=now,
        )
        session.add(existing)
    else:
        existing.rating = value
        existing.updated_at = now

    session.commit()
    session.refresh(existing)
    return supervisor_evaluation_rating_to_dict(existing)


def list_ratings_for_intern(session: Session, actor: User, intern_id: int) -> list[dict]:
    intern = _get_intern(session, intern_id)
    if not _can_view_intern(session, actor, intern):
        raise ForbiddenError("You do not have access to this intern's supervisor evaluation ratings.")

    rows = session.scalars(
        select(SupervisorEvaluationRating)
        .options(
            selectinload(SupervisorEvaluationRating.intern),
            selectinload(SupervisorEvaluationRating.mentor),
            selectinload(SupervisorEvaluationRating.batch),
        )
        .where(SupervisorEvaluationRating.intern_id == intern.id)
        .order_by(SupervisorEvaluationRating.parameter_key)
    ).all()
    return [supervisor_evaluation_rating_to_dict(row) for row in rows]
