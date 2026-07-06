from fastapi import APIRouter, Depends, Query, status
from sqlalchemy.orm import Session

# pyrefly: ignore [missing-import]
from app.dependencies import get_current_user, get_db

# pyrefly: ignore [missing-import]
from app.schemas.student_coordinator import (
    StudentCoordinatorDesignatePayload,
    StudentCoordinatorRecord,
)
from internship_activity_tracker.application import student_coordinator_service
from internship_activity_tracker.infrastructure.models import User

router = APIRouter(prefix="/batches", tags=["Student Coordinators"])


@router.get("/{batch_id}/student-coordinators", response_model=list[StudentCoordinatorRecord])
def list_student_coordinators(
    batch_id: int,
    active_only: bool = Query(default=True, description="If true, only list active designations."),
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    return student_coordinator_service.list_student_coordinators(db, current_user, batch_id, active_only=active_only)


@router.post(
    "/{batch_id}/student-coordinators",
    response_model=StudentCoordinatorRecord,
    status_code=status.HTTP_201_CREATED,
)
def designate_student_coordinator(
    batch_id: int,
    payload: StudentCoordinatorDesignatePayload,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    return student_coordinator_service.designate_student_coordinator(db, current_user, batch_id, payload.user_id)


@router.delete(
    "/{batch_id}/student-coordinators/{user_id}",
    status_code=status.HTTP_204_NO_CONTENT,
)
def revoke_student_coordinator(
    batch_id: int,
    user_id: int,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    student_coordinator_service.revoke_student_coordinator(db, current_user, batch_id, user_id)
    return None
