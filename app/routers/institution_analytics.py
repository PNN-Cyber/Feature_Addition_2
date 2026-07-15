from fastapi import APIRouter, Depends, Header, Query
from sqlalchemy.orm import Session

from app.dependencies import get_current_user, get_db  # pyrefly: ignore [missing-import]

# pyrefly: ignore [missing-import]
from app.schemas.institution_analytics import (
    InstitutionAnalyticsResponse,
    InstitutionDrilldownResponse,
)
from internship_activity_tracker.application import institution_analytics_service
from internship_activity_tracker.infrastructure.models import User

router = APIRouter(tags=["Institution Analytics"])

_401 = {401: {"description": "Corpus login required."}}
_403 = {403: {"description": "Mentor or admin access required."}}


@router.get(
    "/",
    response_model=InstitutionAnalyticsResponse,
    summary="Institution-wise Performance Analytics",
    description=(
        "Mentor/admin-only. Groups interns by institution_name (missing values "
        "grouped under 'Unknown') and returns per-institution averages for "
        "leaderboard score, standup submission rate, and corpus audio "
        "contributions. Sortable via `sort_by`. Filter by batch via `batch_id`."
    ),
    responses={**_401, **_403},
)
def get_institution_analytics(
    batch_id: int | None = Query(default=None, description="Filter to a single batch."),
    sort_by: str = Query(
        default="intern_count",
        description="One of: intern_count, avg_score, avg_standup_rate, "
        "avg_audio_contributions, avg_time_logged_hours.",
    ),
    descending: bool = Query(default=True),
    window_days: int = Query(default=7, ge=1, le=90, description="Rolling window for rate/score averages."),
    x_corpus_token: str = Header(..., alias="X-Corpus-Token"),
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    return institution_analytics_service.get_institution_analytics(
        db,
        current_user,
        x_corpus_token,
        batch_id=batch_id,
        sort_by=sort_by,
        descending=descending,
        window_days=window_days,
    )


@router.get(
    "/{institution_name}/interns",
    response_model=InstitutionDrilldownResponse,
    summary="Institution Drill-down",
    description="Mentor/admin-only. Returns individual interns for a single institution row.",
    responses={**_401, **_403},
)
def get_institution_drilldown(
    institution_name: str,
    batch_id: int | None = Query(default=None),
    window_days: int = Query(default=7, ge=1, le=90),
    x_corpus_token: str = Header(..., alias="X-Corpus-Token"),
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    return institution_analytics_service.get_institution_drilldown(
        db,
        current_user,
        x_corpus_token,
        institution_name,
        batch_id=batch_id,
        window_days=window_days,
    )
