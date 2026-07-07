from typing import Optional

from fastapi import APIRouter, Depends, Query
from sqlalchemy.orm import Session

# pyrefly: ignore [missing-import]
from app.dependencies import get_current_user, get_db, require_mentor_or_admin
from app.schemas.improvement_plans import (
    CorrectionCheckResult,
    DeadlineMissEventCreate,
    DeadlineMissEventResponse,
    ImprovementPlanAcknowledge,
    ImprovementPlanCreate,
    ImprovementPlanResponse,
)
from internship_activity_tracker.application import improvement_plan_service
from internship_activity_tracker.infrastructure.models import User

router = APIRouter(tags=["Improvement Plans"])

_401 = {401: {"description": "Corpus login required."}}
_403 = {403: {"description": "Mentor or admin access required."}}
_404 = {404: {"description": "Not found."}}
_409 = {409: {"description": "Conflict — plan already active or acknowledged."}}


@router.post(
    "/plans",
    response_model=ImprovementPlanResponse,
    summary="Create improvement plan",
    description="Create a new improvement plan for an intern flagged for deadline misses.",
    responses={**_401, **_403, **_409},
)
def create_plan(
    body: ImprovementPlanCreate,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_mentor_or_admin),
):
    return improvement_plan_service.create_improvement_plan(
        db,
        current_user,
        user_id=body.user_id,
        deadline_type=body.deadline_type,
        consecutive_ontime_threshold=body.consecutive_ontime_threshold,
    )


@router.patch(
    "/plans/{plan_id}/acknowledge",
    response_model=ImprovementPlanResponse,
    summary="Acknowledge improvement plan",
    description="Mark an improvement plan as acknowledged by the intern.",
    responses={**_401, **_403, **_404, **_409},
)
def acknowledge_plan(
    plan_id: int,
    body: ImprovementPlanAcknowledge,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_mentor_or_admin),
):
    return improvement_plan_service.acknowledge_plan(
        db, current_user, plan_id=plan_id, acknowledged_at=body.acknowledged_at
    )


@router.post(
    "/miss-events",
    response_model=DeadlineMissEventResponse,
    summary="Record deadline miss event",
    description="Record a missed deadline for an intern.",
    responses={**_401, **_403},
)
def record_miss(
    user_id: int = Query(..., description="The intern who missed the deadline."),
    body: DeadlineMissEventCreate = ...,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_mentor_or_admin),
):
    return improvement_plan_service.record_miss_event(
        db, current_user, user_id=user_id, deadline_type=body.deadline_type, missed_at=body.missed_at
    )


@router.get(
    "/plans",
    response_model=list[ImprovementPlanResponse],
    summary="List improvement plans",
    description="List improvement plans with optional filters.",
    responses=_401,
)
def list_plans(
    user_id: Optional[int] = Query(None, description="Filter by user ID."),
    status: Optional[str] = Query(None, description="Filter by status: 'active' or 'corrected'."),
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    return improvement_plan_service.get_plans(db, current_user, user_id=user_id, status=status)


@router.get(
    "/miss-events",
    response_model=list[DeadlineMissEventResponse],
    summary="List deadline miss events",
    description="List deadline miss events with optional filters.",
    responses=_401,
)
def list_miss_events(
    user_id: Optional[int] = Query(None, description="Filter by user ID."),
    deadline_type: Optional[str] = Query(None, description="Filter by deadline type."),
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    return improvement_plan_service.get_miss_events(db, current_user, user_id=user_id, deadline_type=deadline_type)


@router.post(
    "/plans/{plan_id}/check-correction",
    response_model=CorrectionCheckResult,
    summary="Check for correction",
    description=(
        "Check if an intern has shown enough consecutive on-time completions "
        "after acknowledgment to mark the improvement plan as corrected."
    ),
    responses={**_401, **_403, **_404},
)
def check_correction(
    plan_id: int,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_mentor_or_admin),
):
    return improvement_plan_service.check_for_correction(db, current_user, plan_id=plan_id)
