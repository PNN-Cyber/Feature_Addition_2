from __future__ import annotations

from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

from app.dependencies import get_current_user, get_db
from app.schemas.milestones import MilestoneDashboardResponse
from internship_activity_tracker.application import milestone_service
from internship_activity_tracker.infrastructure.models import User

router = APIRouter(tags=["Milestones"])


@router.get(
    "/milestones",
    response_model=MilestoneDashboardResponse,
    summary="Milestone Dashboard",
    description="Return milestone totals, weekly progress, and intern performance summary.",
    responses={401: {"description": "Corpus login required."}},
)
def milestone_dashboard(
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    return MilestoneDashboardResponse(**milestone_service.dashboard(db, current_user))
