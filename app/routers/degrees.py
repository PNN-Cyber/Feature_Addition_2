from __future__ import annotations

from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

# pyrefly: ignore [missing-import]
from app.dependencies import get_current_user, get_db

# pyrefly: ignore [missing-import]
from app.schemas.roster import DegreeListResponse, DegreePayload, DegreeRecord, DegreeUpdatePayload
from internship_activity_tracker.application import degree_service
from internship_activity_tracker.infrastructure.models import User

router = APIRouter(tags=["Degrees"])

_401 = {401: {"description": "Corpus login required."}}
_403 = {403: {"description": "Admin access required."}}
_404 = {404: {"description": "Degree not found."}}


@router.get(
    "/",
    response_model=DegreeListResponse,
    summary="List Degrees",
    description=(
        "Returns active degree options, for populating the profile-completion dropdown. "
        "Admins may pass include_inactive=true to also see deactivated degrees."
    ),
    response_description="List of degrees.",
    # pyrefly: ignore [bad-argument-type]
    responses=_401,
)
def list_degrees(
    include_inactive: bool = False,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    show_inactive = include_inactive and current_user.role == "admin"
    return DegreeListResponse(
        degrees=[DegreeRecord(**row) for row in degree_service.list_degrees(db, include_inactive=show_inactive)]
    )


@router.post(
    "/",
    response_model=DegreeRecord,
    summary="Create Degree",
    description="Add a new degree to the reference list. Admin only.",
    response_description="The newly created degree.",
    responses={**_401, **_403},
)
def create_degree(
    payload: DegreePayload, db: Session = Depends(get_db), current_user: User = Depends(get_current_user)
):
    return DegreeRecord(**degree_service.create_degree(db, current_user, name=payload.name, level=payload.level))


@router.patch(
    "/{degree_id}",
    response_model=DegreeRecord,
    summary="Update Degree",
    description="Edit a degree's name/level, or deactivate it by setting active=false. Admin only.",
    response_description="The updated degree.",
    responses={**_401, **_403, **_404},
)
def update_degree(
    degree_id: int,
    payload: DegreeUpdatePayload,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    return DegreeRecord(
        **degree_service.update_degree(
            db, current_user, degree_id, name=payload.name, level=payload.level, active=payload.active
        )
    )
