from __future__ import annotations

from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

# pyrefly: ignore [missing-import]
from app.dependencies import get_current_user, get_db

# pyrefly: ignore [missing-import]
from app.schemas.roster import (
    OfficeLocationListResponse,
    OfficeLocationPayload,
    OfficeLocationRecord,
    OfficeLocationUpdatePayload,
)
from internship_activity_tracker.application import office_location_service
from internship_activity_tracker.infrastructure.models import User

router = APIRouter(tags=["Office Locations"])

_401 = {401: {"description": "Corpus login required."}}
_403 = {403: {"description": "Admin access required."}}
_404 = {404: {"description": "Office location not found."}}


@router.get(
    "/",
    response_model=OfficeLocationListResponse,
    summary="List Office Locations",
    description=(
        "Returns active office/work locations, for populating the profile-completion dropdown "
        "(includes remote/WFH entries). Admins may pass include_inactive=true to also see deactivated ones."
    ),
    response_description="List of office locations.",
    # pyrefly: ignore [bad-argument-type]
    responses=_401,
)
def list_office_locations(
    include_inactive: bool = False,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    show_inactive = include_inactive and current_user.role == "admin"
    return OfficeLocationListResponse(
        office_locations=[
            OfficeLocationRecord(**row)
            for row in office_location_service.list_office_locations(db, include_inactive=show_inactive)
        ]
    )


@router.post(
    "/",
    response_model=OfficeLocationRecord,
    summary="Create Office Location",
    description="Add a new office/work location to the reference list. Admin only.",
    response_description="The newly created office location.",
    responses={**_401, **_403},
)
def create_office_location(
    payload: OfficeLocationPayload, db: Session = Depends(get_db), current_user: User = Depends(get_current_user)
):
    return OfficeLocationRecord(
        **office_location_service.create_office_location(
            db,
            current_user,
            name=payload.name,
            address=payload.address,
            city=payload.city,
            state=payload.state,
            is_remote=payload.is_remote,
        )
    )


@router.patch(
    "/{location_id}",
    response_model=OfficeLocationRecord,
    summary="Update Office Location",
    description="Edit an office location's details, or deactivate it by setting active=false. Admin only.",
    response_description="The updated office location.",
    responses={**_401, **_403, **_404},
)
def update_office_location(
    location_id: int,
    payload: OfficeLocationUpdatePayload,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    return OfficeLocationRecord(
        **office_location_service.update_office_location(
            db,
            current_user,
            location_id,
            name=payload.name,
            address=payload.address,
            city=payload.city,
            state=payload.state,
            is_remote=payload.is_remote,
            active=payload.active,
        )
    )
