from __future__ import annotations

from typing import List, Optional

from fastapi import APIRouter, Depends, Query
from sqlalchemy.orm import Session

# pyrefly: ignore [missing-import]
from app.dependencies import get_corpus_token, get_db, get_gitlab_client, require_admin

# pyrefly: ignore [missing-import]
from app.schemas.program_health import ProgramHealthDetailResponse, SnapshotRecordResponse
from internship_activity_tracker.application import program_health_service
from internship_activity_tracker.infrastructure.models import User

router = APIRouter(tags=["Program Health"])


@router.get(
    "/snapshots",
    response_model=List[SnapshotRecordResponse],
    summary="Get Program Health Snapshots",
    description="Retrieve historical program health snapshots filtered by scope and metric key.",
)
def get_snapshots(
    scope_type: Optional[str] = Query(None, description="Scope type: 'batch' or 'org'"),
    scope_id: Optional[int] = Query(None, description="Scope ID (required for 'batch')"),
    metric_key: Optional[str] = Query("sustained_engagement_rate", description="Metric key filter"),
    db: Session = Depends(get_db),
    current_user: User = Depends(require_admin),
):
    _ = current_user
    return program_health_service.get_program_health_snapshots(
        db, scope_type=scope_type, scope_id=scope_id, metric_key=metric_key
    )


@router.post(
    "/snapshots/record",
    response_model=SnapshotRecordResponse,
    summary="Record Program Health Snapshot",
    description="Calculate and record a new program health snapshot.",
)
def record_snapshot(
    scope_type: str = Query(..., description="Scope type: 'batch' or 'org'"),
    scope_id: Optional[int] = Query(None, description="Scope ID (required for 'batch')"),
    metric_key: str = Query("sustained_engagement_rate", description="Metric key to calculate and record"),
    period_start: Optional[str] = Query(None, description="ISO period start date (YYYY-MM-DD)"),
    period_end: Optional[str] = Query(None, description="ISO period end date (YYYY-MM-DD)"),
    db: Session = Depends(get_db),
    gl_client=Depends(get_gitlab_client),
    corpus_token: Optional[str] = Depends(get_corpus_token),
    current_user: User = Depends(require_admin),
):
    return program_health_service.record_program_health_snapshot(
        db,
        gl_client,
        corpus_token,
        scope_type,
        scope_id=scope_id,
        period_start=period_start,
        period_end=period_end,
        actor=current_user,
        metric_key=metric_key,
    )


@router.get(
    "/sustained-engagement-rate",
    response_model=ProgramHealthDetailResponse,
    summary="Calculate Sustained Engagement Rate",
    description="Calculate and return the sustained engagement rate and its components.",
)
def calculate_sustained_engagement_rate(
    scope_type: str = Query(..., description="Scope type: 'batch' or 'org'"),
    scope_id: Optional[int] = Query(None, description="Scope ID (required for 'batch')"),
    period_start: Optional[str] = Query(None, description="ISO period start date (YYYY-MM-DD)"),
    period_end: Optional[str] = Query(None, description="ISO period end date (YYYY-MM-DD)"),
    db: Session = Depends(get_db),
    gl_client=Depends(get_gitlab_client),
    corpus_token: Optional[str] = Depends(get_corpus_token),
    current_user: User = Depends(require_admin),
):
    return program_health_service.calculate_sustained_engagement_rate(
        db,
        gl_client,
        corpus_token,
        scope_type,
        scope_id=scope_id,
        period_start=period_start,
        period_end=period_end,
        actor=current_user,
    )


@router.get(
    "/mentor-faculty-engagement-consistency",
    response_model=ProgramHealthDetailResponse,
    summary="Calculate Mentor/Faculty Engagement Consistency",
    description=(
        "Calculate whether mentor/faculty supervisory capacity is keeping up consistently "
        "using worklog approval turnaround and faculty site-visit signals."
    ),
)
def calculate_mentor_faculty_engagement_consistency(
    scope_type: str = Query(..., description="Scope type: 'batch' or 'org'"),
    scope_id: Optional[int] = Query(None, description="Scope ID (required for 'batch')"),
    period_start: Optional[str] = Query(None, description="ISO period start date (YYYY-MM-DD)"),
    period_end: Optional[str] = Query(None, description="ISO period end date (YYYY-MM-DD)"),
    db: Session = Depends(get_db),
    current_user: User = Depends(require_admin),
):
    _ = current_user
    return program_health_service.calculate_mentor_faculty_engagement_consistency(
        db,
        scope_type,
        scope_id=scope_id,
        period_start=period_start,
        period_end=period_end,
    )
