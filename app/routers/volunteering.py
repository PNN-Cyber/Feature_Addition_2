from __future__ import annotations

from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

# pyrefly: ignore [missing-import]
from app.dependencies import get_current_user, get_db

# pyrefly: ignore [missing-import]
from app.schemas.volunteering import (
    VolunteeringListResponse,
    VolunteeringPayload,
    VolunteeringRecord,
    VolunteeringUpdatePayload,
)
from internship_activity_tracker.application import volunteering_service
from internship_activity_tracker.infrastructure.models import User

router = APIRouter(tags=["Volunteering"])

_401 = {401: {"description": "Corpus login required."}}
_403 = {403: {"description": "You do not have permission to manage or view this volunteering profile."}}
_404 = {404: {"description": "Volunteering entry or user not found."}}


@router.get(
    "",
    response_model=VolunteeringListResponse,
    summary="List My Volunteering",
    description="List volunteering entries for the currently authenticated user, newest start date first.",
    # pyrefly: ignore [bad-argument-type]
    responses=_401,
)
def list_my_volunteering(
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    entries = volunteering_service.list_my_volunteering(db, current_user)
    return VolunteeringListResponse(volunteering=[VolunteeringRecord(**entry) for entry in entries])


@router.post(
    "",
    response_model=VolunteeringRecord,
    status_code=201,
    summary="Create Volunteering Entry",
    description="Create a volunteering entry on the authenticated intern's own profile.",
    responses={**_401, **_403, 409: {"description": "Validation failed."}},
)
def create_volunteering(
    payload: VolunteeringPayload,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    result = volunteering_service.create_volunteering(db, current_user, payload.model_dump())
    return VolunteeringRecord(**result)


@router.get(
    "/users/{user_id}",
    response_model=VolunteeringListResponse,
    summary="List User Volunteering",
    description="Read-only volunteering section for a user profile. Mentors and admins can view accessible profiles.",
    responses={**_401, **_403, **_404},
)
def list_user_volunteering(
    user_id: int,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    entries = volunteering_service.list_user_volunteering(db, current_user, user_id)
    return VolunteeringListResponse(volunteering=[VolunteeringRecord(**entry) for entry in entries])


@router.get(
    "/{volunteering_id}",
    response_model=VolunteeringRecord,
    summary="Get My Volunteering Entry",
    description="Get one volunteering entry owned by the authenticated user.",
    responses={**_401, **_404},
)
def get_my_volunteering(
    volunteering_id: int,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    return VolunteeringRecord(**volunteering_service.get_my_volunteering(db, current_user, volunteering_id))


@router.patch(
    "/{volunteering_id}",
    response_model=VolunteeringRecord,
    summary="Update Volunteering Entry",
    description="Update one volunteering entry owned by the authenticated intern.",
    responses={**_401, **_403, **_404, 409: {"description": "Validation failed."}},
)
def update_volunteering(
    volunteering_id: int,
    payload: VolunteeringUpdatePayload,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    result = volunteering_service.update_volunteering(
        db,
        current_user,
        volunteering_id,
        payload.model_dump(exclude_unset=True),
    )
    return VolunteeringRecord(**result)


@router.delete(
    "/{volunteering_id}",
    status_code=204,
    summary="Delete Volunteering Entry",
    description="Delete one volunteering entry owned by the authenticated intern.",
    responses={**_401, **_403, **_404},
)
def delete_volunteering(
    volunteering_id: int,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    volunteering_service.delete_volunteering(db, current_user, volunteering_id)
