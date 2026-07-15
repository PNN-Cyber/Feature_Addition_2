from __future__ import annotations

import logging

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.orm import Session

# pyrefly: ignore [missing-import]
from app.dependencies import get_current_user, get_db

# pyrefly: ignore [missing-import]
from app.schemas.supervisor_evaluations import (
    PARAMETER_LABELS,
    EvaluationCreateUpdatePayload,
    EvaluationResponse,
    RatingResponse,
)
from internship_activity_tracker.application import supervisor_evaluation_service
from internship_activity_tracker.application.access import can_access_batch
from internship_activity_tracker.application.exceptions import AppError
from internship_activity_tracker.infrastructure.models import User

router = APIRouter(tags=["Supervisor Evaluations"])
logger = logging.getLogger(__name__)


def check_evaluation_read_access(session: Session, user: User, target_user_id: int) -> None:
    """Helper to check if the current user has permission to read the evaluation of target user."""
    if user.role in ("admin", "incharge"):
        return
    if user.id == target_user_id:
        return

    target_user = session.get(User, target_user_id)
    if not target_user or not target_user.batch_id:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Target intern or their batch assignment not found.",
        )

    if user.role == "mentor" and can_access_batch(session, user, target_user.batch_id):
        return
    if user.role == "faculty" and user.batch_id == target_user.batch_id:
        return

    raise HTTPException(
        status_code=status.HTTP_403_FORBIDDEN,
        detail="You do not have permission to view this evaluation.",
    )


@router.post(
    "",
    response_model=EvaluationResponse,
    summary="Submit or Update Supervisor Evaluation",
    description="Submit parameter ratings and overall performance evaluation for an intern.",
)
def submit_evaluation(
    payload: EvaluationCreateUpdatePayload,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    if current_user.role not in ("admin", "mentor"):
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Only admin or mentor roles can submit supervisor evaluations.",
        )

    intern = db.get(User, payload.user_id)
    if not intern or intern.role != "intern":
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Intern not found.",
        )

    if current_user.role == "mentor":
        if not intern.batch_id or not can_access_batch(db, current_user, intern.batch_id):
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="You do not have permission to submit evaluations for this intern.",
            )

    try:
        ratings_dict = [r.model_dump() for r in payload.ratings]
        eval_obj = supervisor_evaluation_service.submit_evaluation(
            db,
            evaluator_id=current_user.id,
            user_id=payload.user_id,
            overall_performance=payload.overall_performance,
            additional_comments=payload.additional_comments,
            ratings_list=ratings_dict,
        )
        db.commit()

        # Format response
        ratings_response = [
            RatingResponse(
                parameter_key=r.parameter_key,
                parameter_label=PARAMETER_LABELS.get(r.parameter_key, r.parameter_key),
                rating=r.rating,
            )
            for r in eval_obj.ratings
        ]

        return EvaluationResponse(
            id=eval_obj.id,
            user_id=eval_obj.user_id,
            evaluated_by=eval_obj.evaluated_by,
            overall_performance=eval_obj.overall_performance,
            additional_comments=eval_obj.additional_comments,
            evaluated_at=eval_obj.evaluated_at.isoformat(),
            ratings=ratings_response,
        )
    except AppError as exc:
        db.rollback()
        raise HTTPException(status_code=exc.status_code, detail=exc.message) from exc
    except Exception as exc:
        db.rollback()
        logger.exception("Failed to submit supervisor evaluation")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR, detail="An internal error occurred."
        ) from exc


@router.get(
    "/{intern_id}",
    response_model=EvaluationResponse,
    summary="Get Supervisor Evaluation",
    description="Retrieve the supervisor evaluation for an intern.",
)
def get_evaluation(
    intern_id: int,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    check_evaluation_read_access(db, current_user, intern_id)

    try:
        eval_obj = supervisor_evaluation_service.get_evaluation(db, intern_id)

        ratings_response = [
            RatingResponse(
                parameter_key=r.parameter_key,
                parameter_label=PARAMETER_LABELS.get(r.parameter_key, r.parameter_key),
                rating=r.rating,
            )
            for r in eval_obj.ratings
        ]

        return EvaluationResponse(
            id=eval_obj.id,
            user_id=eval_obj.user_id,
            evaluated_by=eval_obj.evaluated_by,
            overall_performance=eval_obj.overall_performance,
            additional_comments=eval_obj.additional_comments,
            evaluated_at=eval_obj.evaluated_at.isoformat(),
            ratings=ratings_response,
        )
    except AppError as exc:
        raise HTTPException(status_code=exc.status_code, detail=exc.message) from exc
    except Exception as exc:
        logger.exception("Failed to retrieve supervisor evaluation")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR, detail="An internal error occurred."
        ) from exc
