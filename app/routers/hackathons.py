"""
FastAPI router for hackathons, phases, submissions, and analytics (Issue #32).
"""

from typing import Optional

from fastapi import APIRouter, Depends, Query
from sqlalchemy.orm import Session

# pyrefly: ignore [missing-import]
from app.dependencies import get_current_user, get_db

# pyrefly: ignore [missing-import]
from app.schemas.hackathon import (
    HackathonAnalyticsResponse,
    HackathonCreate,
    HackathonListResponse,
    HackathonPhaseCreate,
    HackathonPhaseRecord,
    HackathonRecord,
    HackathonSubmissionCreate,
    HackathonSubmissionListResponse,
    HackathonSubmissionRecord,
)
from internship_activity_tracker.application import hackathon_service
from internship_activity_tracker.infrastructure.models import User

router = APIRouter(prefix="/hackathons", tags=["Hackathons"])

_401 = {401: {"description": "Login required."}}
_403 = {403: {"description": "Mentor or admin access required."}}
_404 = {404: {"description": "Resource not found."}}
_409 = {409: {"description": "Duplicate name or conflict."}}


@router.post(
    "",
    response_model=HackathonRecord,
    status_code=201,
    summary="Create Hackathon",
    description="Create a new hackathon event and optionally initialize phases.",
    responses={**_401, **_403, **_409},
)
def create_hackathon(
    payload: HackathonCreate,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    phases_dict = [p.model_dump() for p in payload.phases] if payload.phases else None
    return hackathon_service.create_hackathon(
        session=db,
        actor=current_user,
        name=payload.name,
        batch_id=payload.batch_id,
        start_date=payload.start_date,
        end_date=payload.end_date,
        phases=phases_dict,
    )


@router.get(
    "",
    response_model=HackathonListResponse,
    summary="List Hackathons",
    description="List all hackathon events, optionally filtered by batch.",
    responses={**_401},
)
def list_hackathons(
    batch_id: Optional[int] = Query(default=None, description="Filter by batch ID."),
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    results = hackathon_service.list_hackathons(session=db, batch_id=batch_id)
    return {"hackathons": results}


@router.get(
    "/{hackathon_id}",
    response_model=HackathonRecord,
    summary="Get Hackathon Details",
    description="Get details and phases of a specific hackathon.",
    responses={**_401, **_404},
)
def get_hackathon(
    hackathon_id: int,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    return hackathon_service.get_hackathon(session=db, hackathon_id=hackathon_id)


@router.post(
    "/{hackathon_id}/phases",
    response_model=HackathonPhaseRecord,
    status_code=201,
    summary="Add Phase to Hackathon",
    description="Add a new phase (e.g. Ideation, Prototype) to an existing hackathon.",
    responses={**_401, **_403, **_404, **_409},
)
def create_phase(
    hackathon_id: int,
    payload: HackathonPhaseCreate,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    return hackathon_service.create_phase(
        session=db,
        actor=current_user,
        hackathon_id=hackathon_id,
        name=payload.name,
        start_date=payload.start_date,
        end_date=payload.end_date,
        order_index=payload.order_index,
    )


@router.post(
    "/phases/submissions",
    response_model=HackathonSubmissionRecord,
    status_code=201,
    summary="Submit Project for Hackathon Phase",
    description="Submit a project or repository link for a specific hackathon phase.",
    responses={**_401, **_404},
)
def create_submission(
    payload: HackathonSubmissionCreate,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    return hackathon_service.create_submission(
        session=db,
        actor=current_user,
        phase_id=payload.phase_id,
        project_title=payload.project_title,
        submission_url=payload.submission_url,
        team_id=payload.team_id,
        status=payload.status,
    )


@router.get(
    "/{hackathon_id}/submissions",
    response_model=HackathonSubmissionListResponse,
    summary="List Hackathon Submissions",
    description="List submissions for a hackathon, optionally filtered by phase.",
    responses={**_401, **_404},
)
def list_submissions(
    hackathon_id: int,
    phase_id: Optional[int] = Query(default=None, description="Filter by phase ID."),
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    results = hackathon_service.list_submissions(session=db, hackathon_id=hackathon_id, phase_id=phase_id)
    return {"submissions": results}


@router.get(
    "/{hackathon_id}/analytics",
    response_model=HackathonAnalyticsResponse,
    summary="Get Phase-Wise Submission Counts & Visualization Data",
    description="Get phase-wise submission aggregation, chart dataset, and summary table fallback (Issue #32).",
    responses={**_401, **_404},
)
def get_analytics(
    hackathon_id: int,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    return hackathon_service.get_hackathon_analytics(session=db, hackathon_id=hackathon_id)
