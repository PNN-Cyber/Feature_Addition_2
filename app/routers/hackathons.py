from __future__ import annotations

from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

# pyrefly: ignore [missing-import]
from app.dependencies import get_current_user, get_db

# pyrefly: ignore [missing-import]
from app.schemas.hackathon import HackathonPhaseSubmissionCountsResponse
from internship_activity_tracker.application import hackathon_service
from internship_activity_tracker.infrastructure.models import User

router = APIRouter(tags=["Hackathons"])

_401 = {401: {"description": "Corpus login required."}}
_403 = {403: {"description": "Hackathon access required."}}
_404 = {404: {"description": "Hackathon not found."}}


@router.get(
    "/{hackathon_id}/phase-submission-counts",
    response_model=HackathonPhaseSubmissionCountsResponse,
    summary="Get Phase-wise Submission Counts",
    description=(
        "Returns each configured phase for a hackathon with its date range and "
        "submission totals split by accepted, rejected, and pending review status. "
        "Phases with zero submissions are included for chart and table rendering."
    ),
    response_description="Phase-wise submission counts for chart and summary table views.",
    responses={**_401, **_403, **_404},
)
def get_phase_submission_counts(
    hackathon_id: int,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    return hackathon_service.get_phase_submission_counts(db, current_user, hackathon_id)
