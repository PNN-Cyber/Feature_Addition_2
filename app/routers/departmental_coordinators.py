from fastapi import APIRouter, Depends, Query, status
from sqlalchemy.orm import Session

# pyrefly: ignore [missing-import]
from app.dependencies import get_current_user, get_db

# pyrefly: ignore [missing-import]
from app.schemas.departmental_coordinator import (
    DepartmentalCoordinatorDesignatePayload,
    DepartmentalCoordinatorRecord,
)
from internship_activity_tracker.application import departmental_coordinator_service
from internship_activity_tracker.infrastructure.models import User

router = APIRouter(prefix="/batches", tags=["Departmental Coordinators"])


@router.get("/{batch_id}/departmental-coordinators", response_model=list[DepartmentalCoordinatorRecord])
def list_departmental_coordinators(
    batch_id: int,
    active_only: bool = Query(default=True, description="If true, only list active designations."),
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    return departmental_coordinator_service.list_departmental_coordinators(
        db, current_user, batch_id, active_only=active_only
    )


@router.post(
    "/{batch_id}/departmental-coordinators",
    response_model=DepartmentalCoordinatorRecord,
    status_code=status.HTTP_201_CREATED,
)
def designate_departmental_coordinator(
    batch_id: int,
    payload: DepartmentalCoordinatorDesignatePayload,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    return departmental_coordinator_service.designate_departmental_coordinator(
        db, current_user, batch_id, payload.user_id
    )


@router.delete(
    "/{batch_id}/departmental-coordinators/{user_id}",
    status_code=status.HTTP_204_NO_CONTENT,
)
def revoke_departmental_coordinator(
    batch_id: int,
    user_id: int,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    departmental_coordinator_service.revoke_departmental_coordinator(db, current_user, batch_id, user_id)
    return None
