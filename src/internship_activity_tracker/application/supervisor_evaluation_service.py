"""Business logic for supervisor evaluations."""

from __future__ import annotations

from datetime import datetime, timezone
from typing import Any

from sqlalchemy import select
from sqlalchemy.orm import Session, selectinload

from internship_activity_tracker.application.access import can_access_batch
from internship_activity_tracker.application.exceptions import AppError, ForbiddenError, NotFoundError
from internship_activity_tracker.application.supervisor_evaluation_constants import (
    SUPERVISOR_EVALUATION_PARAMETER_KEYS,
    SUPERVISOR_EVALUATION_PARAMETERS,
    SUPERVISOR_EVALUATION_RATING_VALUES,
)
from internship_activity_tracker.infrastructure.models import (
    SupervisorEvaluation,
    SupervisorEvaluationRating,
    User,
)


def _load_evaluation(session: Session, user_id: int) -> SupervisorEvaluation | None:
    return session.scalar(
        select(SupervisorEvaluation)
        .options(selectinload(SupervisorEvaluation.ratings))
        .where(SupervisorEvaluation.user_id == user_id)
    )


def _evaluation_to_dict(evaluation: SupervisorEvaluation) -> dict[str, Any]:
    return {
        "id": evaluation.id,
        "user_id": evaluation.user_id,
        "evaluated_by": evaluation.evaluated_by,
        "overall_performance": evaluation.overall_performance,
        "additional_comments": evaluation.additional_comments,
        "evaluated_at": evaluation.evaluated_at,
        "ratings": [
            {
                "parameter_key": rating.parameter_key,
                "parameter_label": SUPERVISOR_EVALUATION_PARAMETERS[rating.parameter_key],
                "rating": rating.rating,
            }
            for rating in sorted(
                evaluation.ratings,
                key=lambda item: SUPERVISOR_EVALUATION_PARAMETER_KEYS.index(item.parameter_key),
            )
        ],
    }


def _validate_ratings(ratings: list[dict[str, str]]) -> None:
    keys = [item.get("parameter_key", "") for item in ratings]
    if len(keys) != len(set(keys)):
        raise AppError("Each supervisor evaluation parameter may only be rated once.", status_code=422)

    invalid_keys = set(keys) - set(SUPERVISOR_EVALUATION_PARAMETER_KEYS)
    if invalid_keys:
        raise AppError(f"Unknown supervisor evaluation parameter(s): {sorted(invalid_keys)}.", status_code=422)

    missing_keys = set(SUPERVISOR_EVALUATION_PARAMETER_KEYS) - set(keys)
    if missing_keys:
        raise AppError(f"Missing supervisor evaluation rating(s): {sorted(missing_keys)}.", status_code=422)

    for item in ratings:
        if item.get("rating", "") not in SUPERVISOR_EVALUATION_RATING_VALUES:
            raise AppError(
                f"Invalid supervisor evaluation rating '{item.get('rating', '')}'. "
                f"Allowed values: {sorted(SUPERVISOR_EVALUATION_RATING_VALUES)}.",
                status_code=422,
            )


def save_evaluation(
    session: Session,
    actor: User,
    user_id: int,
    payload: dict[str, Any],
) -> dict[str, Any]:
    if actor.role != "mentor":
        raise ForbiddenError("Only mentors can create or update supervisor evaluations.")

    intern = session.get(User, user_id)
    if intern is None or intern.role != "intern":
        raise NotFoundError("Intern not found.")
    if intern.batch_id is None or not can_access_batch(session, actor, intern.batch_id):
        raise ForbiddenError("You do not have access to this intern.")

    ratings: list[dict[str, str]] = payload.get("ratings") or []
    _validate_ratings(ratings)

    overall_performance = payload.get("overall_performance")
    if overall_performance is not None and overall_performance not in SUPERVISOR_EVALUATION_RATING_VALUES:
        raise AppError(
            f"Invalid overall_performance '{overall_performance}'. "
            f"Allowed values: {sorted(SUPERVISOR_EVALUATION_RATING_VALUES)}.",
            status_code=422,
        )

    evaluation = _load_evaluation(session, user_id)
    if evaluation is None:
        evaluation = SupervisorEvaluation(
            user_id=user_id, evaluated_by=actor.id, evaluated_at=datetime.now(timezone.utc)
        )
        session.add(evaluation)
        session.flush()
        evaluation.ratings = [
            SupervisorEvaluationRating(parameter_key=item["parameter_key"], rating=item["rating"]) for item in ratings
        ]
    else:
        existing_ratings = {rating.parameter_key: rating for rating in evaluation.ratings}
        for item in ratings:
            existing_rating = existing_ratings.get(item["parameter_key"])
            if existing_rating is None:
                evaluation.ratings.append(
                    SupervisorEvaluationRating(parameter_key=item["parameter_key"], rating=item["rating"])
                )
            else:
                existing_rating.rating = item["rating"]

    evaluation.evaluated_by = actor.id
    evaluation.overall_performance = overall_performance
    evaluation.additional_comments = (payload.get("additional_comments") or "").strip() or None
    evaluation.evaluated_at = datetime.now(timezone.utc)
    session.flush()

    loaded = _load_evaluation(session, user_id)
    return _evaluation_to_dict(loaded)  # type: ignore[arg-type]


def get_evaluation(session: Session, actor: User, user_id: int) -> dict[str, Any]:
    intern = session.get(User, user_id)
    if intern is None or intern.role != "intern":
        raise NotFoundError("Intern not found.")

    if actor.role == "intern" and actor.id != user_id:
        raise ForbiddenError("You can only view your own supervisor evaluation.")
    if actor.role == "mentor" and (intern.batch_id is None or not can_access_batch(session, actor, intern.batch_id)):
        raise ForbiddenError("You do not have access to this intern.")
    if actor.role not in {"intern", "mentor", "admin"}:
        raise ForbiddenError("You do not have permission to view this supervisor evaluation.")

    evaluation = _load_evaluation(session, user_id)
    if evaluation is None:
        raise NotFoundError("No supervisor evaluation found for this intern.")
    return _evaluation_to_dict(evaluation)
