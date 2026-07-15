"""Supervisor evaluation API."""

from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

# pyrefly: ignore [missing-import]
from app.dependencies import get_current_user, get_db

# pyrefly: ignore [missing-import]
from app.schemas.supervisor_evaluation import SupervisorEvaluationPayload, SupervisorEvaluationResponse
from internship_activity_tracker.application import supervisor_evaluation_service
from internship_activity_tracker.infrastructure.models import User

router = APIRouter(tags=["Supervisor Evaluations"])


@router.put("/{user_id}", response_model=SupervisorEvaluationResponse)
def save_supervisor_evaluation(
    user_id: int,
    payload: SupervisorEvaluationPayload,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> SupervisorEvaluationResponse:
    result = supervisor_evaluation_service.save_evaluation(
        db,
        current_user,
        user_id,
        payload.model_dump(),
    )
    return SupervisorEvaluationResponse(**result)


@router.get("/{user_id}", response_model=SupervisorEvaluationResponse)
def get_supervisor_evaluation(
    user_id: int,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> SupervisorEvaluationResponse:
    return SupervisorEvaluationResponse(**supervisor_evaluation_service.get_evaluation(db, current_user, user_id))
