from fastapi import APIRouter, Depends, Query
from sqlalchemy.orm import Session

# pyrefly: ignore [missing-import]
from app.dependencies import get_current_user, get_db

# pyrefly: ignore [missing-import]
from app.schemas.roster import DegreeListResponse, DegreePayload, DegreeRecord, DegreeUpdatePayload
from internship_activity_tracker.application import degree_service
from internship_activity_tracker.infrastructure.models import User

router = APIRouter(tags=["Degrees"])

_401 = {401: {"description": "Corpus login required."}}
_404 = {404: {"description": "Degree not found."}}


@router.get(
    "/",
    response_model=DegreeListResponse,
    summary="List Degrees",
    description="Returns degree reference values. Use `active=true` to show selectable degrees only.",
    response_description="List of degrees.",
    # pyrefly: ignore [bad-argument-type]
    responses=_401,
)
def list_degrees(
    active: bool | None = Query(default=None),
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    _ = current_user
    return DegreeListResponse(degrees=[DegreeRecord(**row) for row in degree_service.list_degrees(db, active=active)])


@router.post(
    "/",
    response_model=DegreeRecord,
    summary="Create Degree",
    description="Create a degree reference value. Admin only.",
    response_description="The newly created degree.",
    responses={**_401, 403: {"description": "Admin access required."}},
)
def create_degree(
    payload: DegreePayload, db: Session = Depends(get_db), current_user: User = Depends(get_current_user)
):
    return DegreeRecord(
        **degree_service.create_degree(db, current_user, name=payload.name, level=payload.level, active=payload.active)
    )


@router.patch(
    "/{degree_id}",
    response_model=DegreeRecord,
    summary="Update Degree",
    description="Update a degree reference value. Admin only.",
    response_description="The updated degree.",
    responses={**_401, **_404},
)
def update_degree(
    degree_id: int,
    payload: DegreeUpdatePayload,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    return DegreeRecord(
        **degree_service.update_degree(
            db,
            current_user,
            degree_id,
            name=payload.name,
            level=payload.level,
            active=payload.active,
        )
    )


@router.delete(
    "/{degree_id}",
    summary="Delete Degree",
    description="Delete a degree reference value. Admin only.",
    response_description="Status ok.",
    responses={**_401, **_404},
)
def delete_degree(degree_id: int, db: Session = Depends(get_db), current_user: User = Depends(get_current_user)):
    degree_service.delete_degree(db, current_user, degree_id)
    return {"status": "ok"}
