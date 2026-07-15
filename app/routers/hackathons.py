from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

# pyrefly: ignore [missing-import]
from app.dependencies import get_current_user, get_db

# pyrefly: ignore [missing-import]
from app.schemas.hackathon import (
    HackathonPayload,
    HackathonPhasePayload,
    HackathonPhaseRecord,
    HackathonPhaseUpdatePayload,
    HackathonRecord,
    HackathonUpdatePayload,
)
from internship_activity_tracker.application import hackathon_service
from internship_activity_tracker.infrastructure.models import User

router = APIRouter(tags=["Hackathons"])

_401 = {401: {"description": "Login required."}}
_403 = {403: {"description": "Admin access required."}}
_404 = {404: {"description": "Hackathon not found."}}
_409 = {409: {"description": "Validation failed."}}


@router.post(
    "",
    response_model=HackathonRecord,
    status_code=201,
    summary="Create Hackathon",
    description="Admin-only. Create a hackathon. It starts in `draft` status; end_date must be after start_date.",
    responses={**_401, **_403, **_409},
)
def create_hackathon(
    payload: HackathonPayload,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    result = hackathon_service.create_hackathon(
        db,
        current_user,
        name=payload.name,
        description=payload.description,
        start_date=payload.start_date,
        end_date=payload.end_date,
        max_team_size=payload.max_team_size,
    )
    return HackathonRecord(**result)


@router.patch(
    "/{hackathon_id}",
    response_model=HackathonRecord,
    summary="Update Hackathon",
    description=(
        "Admin-only. Update hackathon details. Only the supplied fields change. "
        "The window cannot be narrowed past an existing phase's submission_deadline."
    ),
    responses={**_401, **_403, **_404, **_409},
)
def update_hackathon(
    hackathon_id: int,
    payload: HackathonUpdatePayload,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    result = hackathon_service.update_hackathon(
        db,
        current_user,
        hackathon_id=hackathon_id,
        name=payload.name,
        description=payload.description,
        start_date=payload.start_date,
        end_date=payload.end_date,
        max_team_size=payload.max_team_size,
        status=payload.status,
    )
    return HackathonRecord(**result)


@router.delete(
    "/{hackathon_id}",
    response_model=HackathonRecord,
    summary="Cancel Hackathon",
    description=(
        "Admin-only. Soft-delete: sets `status` to `cancelled` and returns the updated hackathon. "
        "The row and its phases, registrations, and submissions are retained."
    ),
    responses={**_401, **_403, **_404},
)
def cancel_hackathon(
    hackathon_id: int,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    result = hackathon_service.cancel_hackathon(db, current_user, hackathon_id)
    return HackathonRecord(**result)


@router.post(
    "/{hackathon_id}/phases",
    response_model=HackathonPhaseRecord,
    status_code=201,
    summary="Add Phase",
    description="Admin-only. Add a phase to a hackathon. The submission_deadline must fall within the hackathon window.",
    responses={**_401, **_403, **_404, **_409},
)
def add_phase(
    hackathon_id: int,
    payload: HackathonPhasePayload,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    result = hackathon_service.add_phase(
        db,
        current_user,
        hackathon_id=hackathon_id,
        name=payload.name,
        description=payload.description,
        order=payload.order,
        submission_deadline=payload.submission_deadline,
        max_score=payload.max_score,
    )
    return HackathonPhaseRecord(**result)


@router.patch(
    "/{hackathon_id}/phases/{phase_id}",
    response_model=HackathonPhaseRecord,
    summary="Update Phase",
    description="Admin-only. Update a phase. A new submission_deadline must stay within the hackathon window.",
    responses={**_401, **_403, 404: {"description": "Hackathon or phase not found."}, **_409},
)
def update_phase(
    hackathon_id: int,
    phase_id: int,
    payload: HackathonPhaseUpdatePayload,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    result = hackathon_service.update_phase(
        db,
        current_user,
        hackathon_id=hackathon_id,
        phase_id=phase_id,
        name=payload.name,
        description=payload.description,
        order=payload.order,
        submission_deadline=payload.submission_deadline,
        max_score=payload.max_score,
    )
    return HackathonPhaseRecord(**result)


@router.delete(
    "/{hackathon_id}/phases/{phase_id}",
    status_code=204,
    summary="Delete Phase",
    description="Admin-only. Permanently remove a phase and its submissions.",
    responses={**_401, **_403, 404: {"description": "Hackathon or phase not found."}},
)
def delete_phase(
    hackathon_id: int,
    phase_id: int,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    hackathon_service.delete_phase(db, current_user, hackathon_id, phase_id)
