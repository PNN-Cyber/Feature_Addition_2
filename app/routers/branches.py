from fastapi import APIRouter, Depends, Query
from sqlalchemy.orm import Session

# pyrefly: ignore [missing-import]
from app.dependencies import get_current_user, get_db
# pyrefly: ignore [missing-import]
from app.schemas.roster import BranchListResponse, BranchPayload, BranchRecord, BranchUpdatePayload
from internship_activity_tracker.application import branch_service
from internship_activity_tracker.infrastructure.models import User

router = APIRouter(tags=["Branches"])

_401 = {401: {"description": "Corpus login required."}}
_404 = {404: {"description": "Branch not found."}}


@router.get(
    "/",
    response_model=BranchListResponse,
    summary="List Branches",
    description="Returns branch reference values. Filter by `degree_id` to get branches for a specific degree.",
    response_description="List of branches.",
    # pyrefly: ignore [bad-argument-type]
    responses=_401,
)
def list_branches(
    degree_id: int | None = Query(default=None),
    active: bool | None = Query(default=None),
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    _ = current_user
    return BranchListResponse(
        branches=[
            BranchRecord(**row)
            for row in branch_service.list_branches(db, degree_id=degree_id, active=active)
        ]
    )


@router.post(
    "/",
    response_model=BranchRecord,
    summary="Create Branch",
    description="Create a branch reference value. Admin only.",
    response_description="The newly created branch.",
    responses={**_401, 403: {"description": "Admin access required."}},
)
def create_branch(
    payload: BranchPayload, db: Session = Depends(get_db), current_user: User = Depends(get_current_user)
):
    return BranchRecord(
        **branch_service.create_branch(
            db, current_user, name=payload.name, degree_id=payload.degree_id, active=payload.active
        )
    )


@router.patch(
    "/{branch_id}",
    response_model=BranchRecord,
    summary="Update Branch",
    description="Update a branch reference value. Admin only.",
    response_description="The updated branch.",
    responses={**_401, **_404},
)
def update_branch(
    branch_id: int,
    payload: BranchUpdatePayload,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    return BranchRecord(
        **branch_service.update_branch(
            db,
            current_user,
            branch_id,
            name=payload.name,
            active=payload.active,
        )
    )


@router.delete(
    "/{branch_id}",
    summary="Delete Branch",
    description="Delete a branch reference value. Admin only.",
    response_description="Status ok.",
    responses={**_401, **_404},
)
def delete_branch(branch_id: int, db: Session = Depends(get_db), current_user: User = Depends(get_current_user)):
    branch_service.delete_branch(db, current_user, branch_id)
    return {"status": "ok"}
