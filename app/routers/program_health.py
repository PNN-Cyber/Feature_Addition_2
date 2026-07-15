from fastapi import APIRouter, Depends, Query, status
from sqlalchemy.orm import Session

from app.dependencies import get_current_user, get_db
from app.schemas.program_health import (
    BatchGrowthComputeRequest,
    BatchGrowthSnapshot,
    BatchGrowthTrendResponse,
)
from internship_activity_tracker.application import program_health_service
from internship_activity_tracker.infrastructure.models import User

router = APIRouter(tags=["Program Health"])
_401 = {401: {"description": "Login required."}}
_403 = {403: {"description": "Admin access required."}}
_404 = {404: {"description": "Batch not found."}}


@router.post(
    "/batch-growth/compute",
    response_model=BatchGrowthSnapshot,
    status_code=status.HTTP_200_OK,
    summary="Compute Batch Growth Snapshot",
    description="Admin-only. Computes and stores a batch_growth snapshot for a batch, or org-wide if batch_id is omitted.",
    responses={**_401, **_403, **_404},
)
def compute_batch_growth(
    payload: BatchGrowthComputeRequest,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    result = program_health_service.compute_batch_growth(
        db,
        current_user,
        batch_id=payload.batch_id,
        period_start=payload.period_start,
        period_end=payload.period_end,
    )
    return BatchGrowthSnapshot(**result)


@router.get(
    "/batch-growth",
    response_model=BatchGrowthTrendResponse,
    summary="Get Batch Growth Trend",
    description="Admin-only. Returns stored batch_growth snapshots over time, optionally filtered to one batch.",
    responses={**_401, **_403},
)
def get_batch_growth_trend(
    batch_id: int | None = Query(default=None),
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    snapshots = program_health_service.get_batch_growth_trend(db, current_user, batch_id=batch_id)
    return BatchGrowthTrendResponse(snapshots=[BatchGrowthSnapshot(**s) for s in snapshots])