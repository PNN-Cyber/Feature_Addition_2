from __future__ import annotations

from datetime import datetime, timezone

from sqlalchemy import select
from sqlalchemy.orm import Session, selectinload

from internship_activity_tracker.application.exceptions import AppError, NotFoundError
from internship_activity_tracker.infrastructure.models import (
    SupervisorEvaluation,
    SupervisorEvaluationRating,
    User,
)

VALID_RATINGS = {"needs_improvement", "satisfactory", "good", "excellent"}
VALID_PARAMETERS = {"analyzes_problems_effectively"}
PARAMETER_LABELS = {"analyzes_problems_effectively": "Analyzes problems effectively"}


def submit_evaluation(
    session: Session,
    evaluator_id: int,
    user_id: int,
    overall_performance: str | None,
    additional_comments: str | None,
    ratings_list: list[dict[str, str]],
) -> SupervisorEvaluation:
    """
    Submits or updates a supervisor evaluation for an intern.
    """
    # Verify intern exists and is indeed an intern
    intern = session.get(User, user_id)
    if not intern or intern.role != "intern":
        raise NotFoundError("Intern not found.")

    # Validate overall_performance if provided
    if overall_performance and overall_performance not in VALID_RATINGS:
        raise AppError(f"Invalid overall performance rating: {overall_performance}. Must be one of {VALID_RATINGS}.")

    # Validate all ratings in the payload
    if not ratings_list:
        raise AppError("At least one parameter rating is required.")

    for r in ratings_list:
        param_key = r.get("parameter_key")
        rating_val = r.get("rating")

        if param_key not in VALID_PARAMETERS:
            raise AppError(f"Invalid parameter key: {param_key}. Only {VALID_PARAMETERS} is accepted.")
        if rating_val not in VALID_RATINGS:
            raise AppError(f"Invalid rating: {rating_val}. Must be one of {VALID_RATINGS}.")

    # Check if evaluation already exists for this intern
    evaluation = session.scalar(
        select(SupervisorEvaluation)
        .options(selectinload(SupervisorEvaluation.ratings))
        .where(SupervisorEvaluation.user_id == user_id)
    )

    now = datetime.now(timezone.utc)

    if evaluation:
        # Update path
        evaluation.evaluated_by = evaluator_id
        evaluation.overall_performance = overall_performance
        evaluation.additional_comments = additional_comments
        evaluation.evaluated_at = now

        # Delete existing ratings to replace them
        for rating in list(evaluation.ratings):
            session.delete(rating)
        evaluation.ratings.clear()
        session.flush()
    else:
        # Create path
        evaluation = SupervisorEvaluation(
            user_id=user_id,
            evaluated_by=evaluator_id,
            overall_performance=overall_performance,
            additional_comments=additional_comments,
            evaluated_at=now,
        )
        session.add(evaluation)

    # Add the new ratings
    for r in ratings_list:
        rating_obj = SupervisorEvaluationRating(
            parameter_key=r["parameter_key"],
            rating=r["rating"],
        )
        evaluation.ratings.append(rating_obj)

    session.flush()
    return evaluation


def get_evaluation(session: Session, user_id: int) -> SupervisorEvaluation:
    """
    Retrieves the supervisor evaluation for an intern.
    """
    evaluation = session.scalar(
        select(SupervisorEvaluation)
        .options(selectinload(SupervisorEvaluation.ratings))
        .where(SupervisorEvaluation.user_id == user_id)
    )
    if not evaluation:
        raise NotFoundError("Supervisor evaluation not found for this intern.")
    return evaluation
