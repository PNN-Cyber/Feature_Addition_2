from fastapi import APIRouter, Depends, Query
from sqlalchemy.orm import Session

# pyrefly: ignore [missing-import]
from app.dependencies import get_current_user, get_db

# pyrefly: ignore [missing-import]
from app.schemas.student_coordinator import (
    StudentCoordinatorBatchSummary,
    StudentCoordinatorListResponse,
    StudentCoordinatorPayload,
    StudentCoordinatorRecord,
)
from internship_activity_tracker.application import student_coordinator_service
from internship_activity_tracker.infrastructure.models import User

router = APIRouter(tags=["Student Coordinators"])

_401 = {401: {"description": "Login required."}}
_403 = {403: {"description": "Permission denied."}}
_404 = {404: {"description": "Designation, user, or batch not found."}}


@router.get(
    "",
    response_model=StudentCoordinatorListResponse,
    summary="List Student Coordinator Designations",
    responses={**_401, **_403},
)
def list_designations(
    batch_id: int | None = Query(default=None),
    active_only: bool = Query(default=False),
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    rows = student_coordinator_service.list_designations(
        db,
        current_user,
        batch_id=batch_id,
        active_only=active_only,
    )
    return StudentCoordinatorListResponse(coordinators=[StudentCoordinatorRecord(**row) for row in rows])


@router.post(
    "",
    response_model=StudentCoordinatorRecord,
    status_code=201,
    summary="Designate Student Coordinator",
    responses={**_401, **_403, **_404, 409: {"description": "Invalid or duplicate designation."}},
)
def assign_designation(
    payload: StudentCoordinatorPayload,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    row = student_coordinator_service.assign_coordinator(
        db,
        current_user,
        user_id=payload.user_id,
        batch_id=payload.batch_id,
    )
    return StudentCoordinatorRecord(**row)


@router.delete(
    "/{user_id}/batches/{batch_id}",
    response_model=StudentCoordinatorRecord,
    summary="Revoke Student Coordinator",
    responses={**_401, **_403, **_404},
)
def revoke_designation(
    user_id: int,
    batch_id: int,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    row = student_coordinator_service.revoke_coordinator(
        db,
        current_user,
        user_id=user_id,
        batch_id=batch_id,
    )
    return StudentCoordinatorRecord(**row)


@router.get(
    "/me",
    response_model=StudentCoordinatorListResponse,
    summary="List My Student Coordinator Designations",
    responses=_401,
)
def list_my_designations(
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    rows = student_coordinator_service.get_my_designations(db, current_user)
    return StudentCoordinatorListResponse(coordinators=[StudentCoordinatorRecord(**row) for row in rows])


@router.get(
    "/me/summary",
    response_model=StudentCoordinatorBatchSummary,
    summary="Student Coordinator Batch Summary",
    responses={**_401, **_403},
)
def get_my_batch_summary(
    batch_id: int | None = Query(default=None),
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    return StudentCoordinatorBatchSummary(
        **student_coordinator_service.get_my_batch_summary(db, current_user, batch_id=batch_id)
    )
