from __future__ import annotations

from typing import Optional

from fastapi import APIRouter, Depends, Query
from sqlalchemy.orm import Session

# pyrefly: ignore [missing-import]
from app.dependencies import get_current_user, get_db

# pyrefly: ignore [missing-import]
from app.schemas.office_location import (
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
    description="Returns all active work locations, or all locations if admin.",
    response_description="List of work locations.",
    responses=_401,
)
def list_office_locations(
    active_only: Optional[bool] = Query(default=None, description="Filter active locations only."),
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    results = office_location_service.list_office_locations(db, current_user, active_only=active_only)
    return OfficeLocationListResponse(locations=[OfficeLocationRecord(**loc) for loc in results])


@router.post(
    "/",
    response_model=OfficeLocationRecord,
    summary="Create Office Location",
    description="Create a new office/work location. Admin only.",
    response_description="The newly created office location.",
    responses={**_401, **_403},
)
def create_office_location(
    payload: OfficeLocationPayload,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    result = office_location_service.create_office_location(
        db,
        current_user,
        name=payload.name,
        address=payload.address,
        city=payload.city,
        state=payload.state,
        is_remote=payload.is_remote,
    )
    return OfficeLocationRecord(**result)


@router.patch(
    "/{location_id}",
    response_model=OfficeLocationRecord,
    summary="Update Office Location",
    description="Update an existing office/work location. Admin only.",
    response_description="The updated office location.",
    responses={**_401, **_403, **_404},
)
def update_office_location(
    location_id: int,
    payload: OfficeLocationUpdatePayload,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    result = office_location_service.update_office_location(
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
    return OfficeLocationRecord(**result)


@router.delete(
    "/{location_id}",
    response_model=OfficeLocationRecord,
    summary="Deactivate Office Location",
    description="Deactivate an existing office/work location. Admin only.",
    response_description="The deactivated office location.",
    responses={**_401, **_403, **_404},
)
def deactivate_office_location(
    location_id: int,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    result = office_location_service.deactivate_office_location(db, current_user, location_id)
    return OfficeLocationRecord(**result)
