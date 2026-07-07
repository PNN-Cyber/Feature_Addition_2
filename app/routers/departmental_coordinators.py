"""Departmental Coordinator router — batch-scoped mentor designations."""

from fastapi import APIRouter, Depends, Query
from sqlalchemy.orm import Session

# pyrefly: ignore [missing-import]
from app.dependencies import get_current_user, get_db

# pyrefly: ignore [missing-import]
from app.schemas.roster import (
    DepartmentalCoordinatorListResponse,
    DepartmentalCoordinatorPayload,
    DepartmentalCoordinatorRecord,
)
from internship_activity_tracker.application import departmental_coordinator_service
from internship_activity_tracker.infrastructure.models import User

router = APIRouter(tags=["Departmental Coordinators"])


@router.get("", response_model=DepartmentalCoordinatorListResponse)
def list_departmental_coordinators(
    include_revoked: bool = Query(default=False),
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    return DepartmentalCoordinatorListResponse(
        designations=[
            DepartmentalCoordinatorRecord(**row)
            for row in departmental_coordinator_service.list_designations(
                db, current_user, include_revoked=include_revoked
            )
        ]
    )


@router.post("", response_model=DepartmentalCoordinatorRecord)
def designate_departmental_coordinator(
    payload: DepartmentalCoordinatorPayload,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    return DepartmentalCoordinatorRecord(
        **departmental_coordinator_service.designate(db, current_user, payload.user_id, payload.batch_id)
    )


@router.delete("/{user_id}/batches/{batch_id}", response_model=DepartmentalCoordinatorRecord)
def revoke_departmental_coordinator(
    user_id: int,
    batch_id: int,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    return DepartmentalCoordinatorRecord(
        **departmental_coordinator_service.revoke(db, current_user, user_id, batch_id)
    )
