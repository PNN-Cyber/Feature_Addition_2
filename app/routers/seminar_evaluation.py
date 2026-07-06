from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.orm import Session

# pyrefly: ignore [missing-import]
from app.dependencies import get_current_user, get_db

# pyrefly: ignore [missing-import]
from app.schemas.seminar_evaluation import SeminarEvaluationCreate, SeminarEvaluationResponse
from internship_activity_tracker.application import seminar_service

router = APIRouter(prefix="/seminar-evaluations", tags=["Seminar Evaluations"])


@router.post("/", response_model=SeminarEvaluationResponse)
def log_seminar_evaluation(
    evaluation_data: SeminarEvaluationCreate,
    db: Session = Depends(get_db),
    current_user=Depends(get_current_user),
):
    """Faculty endpoint to record a seminar evaluation."""
    user_role = getattr(current_user, "role", None) or current_user.get("role")
    user_id = getattr(current_user, "id", None) or current_user.get("id")

    if user_role != "faculty":
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Only faculty can record seminar evaluations",
        )

    return seminar_service.create_seminar_evaluation(db=db, faculty_id=user_id, evaluation_data=evaluation_data)


@router.get("/{user_id}", response_model=SeminarEvaluationResponse)
def get_evaluation(
    user_id: int,
    db: Session = Depends(get_db),
    current_user=Depends(get_current_user),
):
    """Retrieve an evaluation record for a specific intern."""
    evaluation = seminar_service.get_seminar_evaluation(db=db, user_id=user_id)
    if not evaluation:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Seminar evaluation not found for this intern",
        )
    return evaluation
