from __future__ import annotations

from typing import Any

from sqlalchemy import select
from sqlalchemy.orm import Session, selectinload

from internship_activity_tracker.application.access import can_access_batch
from internship_activity_tracker.application.exceptions import ConflictError, ForbiddenError, NotFoundError
from internship_activity_tracker.application.serializers import supervisor_evaluation_to_dict
from internship_activity_tracker.application.supervisor_evaluation_parameters import (
    RATING_SCALE,
    SUPERVISOR_EVALUATION_PARAMETERS,
    ParameterMetadata,
    list_parameter_metadata,
)
from internship_activity_tracker.infrastructure.models import (
    SupervisorEvaluation,
    SupervisorEvaluationRating,
    User,
)

RATING_VALUES = set(RATING_SCALE)
RATING_POINTS = {rating: points for points, rating in enumerate(RATING_SCALE, start=1)}

# Re-exported for backwards compatibility with earlier import paths.
__all__ = [
    "SUPERVISOR_EVALUATION_PARAMETERS",
    "get_evaluation",
    "get_evaluation_for_intern",
    "list_evaluations",
    "list_rubric",
    "supervisor_evaluation_score",
    "upsert_evaluation",
]


def list_rubric() -> list[ParameterMetadata]:
    """Return the ordered rubric metadata (labels + data signals) for display."""
    return list_parameter_metadata()


def _evaluation_query():
    return select(SupervisorEvaluation).options(
        selectinload(SupervisorEvaluation.user).selectinload(User.batch),
        selectinload(SupervisorEvaluation.evaluator),
        selectinload(SupervisorEvaluation.ratings),
    )


def _load_evaluation(session: Session, evaluation_id: int) -> SupervisorEvaluation:
    evaluation = session.scalar(_evaluation_query().where(SupervisorEvaluation.id == evaluation_id))
    if evaluation is None:
        raise NotFoundError("Supervisor evaluation not found.")
    return evaluation


def _load_intern(session: Session, user_id: int) -> User:
    intern = session.get(User, user_id)
    if intern is None:
        raise NotFoundError("Intern not found.")
    if intern.role != "intern":
        raise ConflictError("Supervisor evaluations can only be submitted for interns.")
    if intern.batch_id is None:
        raise ConflictError("Intern must be assigned to a batch before evaluation.")
    return intern


def _require_can_evaluate(session: Session, actor: User, intern: User) -> None:
    if actor.role not in {"mentor", "admin"}:
        raise ForbiddenError("Only mentors and admins can submit supervisor evaluations.")
    if intern.batch_id is None or not can_access_batch(session, actor, intern.batch_id):
        raise ForbiddenError("You do not have access to evaluate this intern.")


def _require_can_view(session: Session, actor: User, evaluation: SupervisorEvaluation) -> None:
    if actor.role == "admin":
        return
    if actor.role == "intern" and evaluation.user_id == actor.id:
        return
    if actor.role == "mentor" and evaluation.user.batch_id is not None:
        if can_access_batch(session, actor, evaluation.user.batch_id):
            return
    raise ForbiddenError("You do not have access to this supervisor evaluation.")


def _validate_rating(value: str | None, *, field_name: str) -> str | None:
    if value is None:
        return None
    rating = value.strip().lower()
    if rating not in RATING_VALUES:
        raise ConflictError(f"{field_name} must be one of: {', '.join(sorted(RATING_VALUES))}.")
    return rating


def _validate_ratings(ratings: dict[str, str]) -> dict[str, str]:
    received = set(ratings)
    required = set(SUPERVISOR_EVALUATION_PARAMETERS)
    missing = sorted(required - received)
    unknown = sorted(received - required)
    if missing:
        raise ConflictError(f"Missing supervisor evaluation parameters: {', '.join(missing)}.")
    if unknown:
        raise ConflictError(f"Unknown supervisor evaluation parameters: {', '.join(unknown)}.")
    return {key: _validate_rating(value, field_name=key) or "" for key, value in ratings.items()}


def supervisor_evaluation_score(ratings: dict[str, str]) -> float:
    if not ratings:
        return 0.0
    total = sum(RATING_POINTS[rating] for rating in ratings.values())
    return round((total / (len(ratings) * 4)) * 100, 2)


def upsert_evaluation(
    session: Session,
    actor: User,
    *,
    user_id: int,
    ratings: dict[str, str],
    overall_performance: str | None = None,
    additional_comments: str | None = None,
) -> dict[str, Any]:
    intern = _load_intern(session, user_id)
    _require_can_evaluate(session, actor, intern)
    validated_ratings = _validate_ratings(ratings)
    overall = _validate_rating(overall_performance, field_name="overall_performance")

    evaluation = session.scalar(select(SupervisorEvaluation).where(SupervisorEvaluation.user_id == intern.id))
    if evaluation is None:
        evaluation = SupervisorEvaluation(user_id=intern.id, evaluated_by=actor.id)
        session.add(evaluation)
        session.flush()
    else:
        evaluation.evaluated_by = actor.id

    evaluation.overall_performance = overall
    evaluation.additional_comments = additional_comments.strip() if additional_comments else None

    existing = {rating.parameter_key: rating for rating in evaluation.ratings}
    for parameter_key, rating_value in validated_ratings.items():
        row = existing.get(parameter_key)
        if row is None:
            # Append through the relationship so the in-memory ``ratings``
            # collection stays in sync with what was just persisted — a plain
            # ``session.add`` with a raw FK would leave the cached (empty)
            # collection stale on reload.
            evaluation.ratings.append(
                SupervisorEvaluationRating(
                    parameter_key=parameter_key,
                    rating=rating_value,
                )
            )
        else:
            row.rating = rating_value

    session.flush()
    return supervisor_evaluation_to_dict(_load_evaluation(session, evaluation.id))


def get_evaluation(session: Session, actor: User, evaluation_id: int) -> dict[str, Any]:
    evaluation = _load_evaluation(session, evaluation_id)
    _require_can_view(session, actor, evaluation)
    return supervisor_evaluation_to_dict(evaluation)


def get_evaluation_for_intern(session: Session, actor: User, user_id: int) -> dict[str, Any]:
    evaluation = session.scalar(_evaluation_query().where(SupervisorEvaluation.user_id == user_id))
    if evaluation is None:
        raise NotFoundError("Supervisor evaluation not found.")
    _require_can_view(session, actor, evaluation)
    return supervisor_evaluation_to_dict(evaluation)


def list_evaluations(session: Session, actor: User) -> list[dict[str, Any]]:
    query = _evaluation_query().order_by(SupervisorEvaluation.evaluated_at.desc(), SupervisorEvaluation.id.desc())
    if actor.role == "admin":
        evaluations = session.scalars(query).all()
    elif actor.role == "mentor":
        evaluations = [
            evaluation
            for evaluation in session.scalars(query).all()
            if evaluation.user.batch_id is not None and can_access_batch(session, actor, evaluation.user.batch_id)
        ]
    elif actor.role == "intern":
        evaluations = session.scalars(query.where(SupervisorEvaluation.user_id == actor.id)).all()
    else:
        raise ForbiddenError("You do not have permission to view supervisor evaluations.")
    return [supervisor_evaluation_to_dict(evaluation) for evaluation in evaluations]
