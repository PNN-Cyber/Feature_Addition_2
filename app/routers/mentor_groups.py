from fastapi import APIRouter, Depends, Query
from sqlalchemy.orm import Session

# pyrefly: ignore [missing-import]
from app.dependencies import get_current_user, get_db

# pyrefly: ignore [missing-import]
from app.schemas.roster import (
    MentorGroupListResponse,
    MentorGroupPayload,
    MentorGroupRecord,
    MentorGroupUpdatePayload,
)
from internship_activity_tracker.application import mentor_group_service
from internship_activity_tracker.infrastructure.models import User

router = APIRouter(tags=["Mentor Groups"])

_401 = {401: {"description": "Login required."}}
_403 = {403: {"description": "Mentor or admin access required."}}
_404 = {404: {"description": "Group not found."}}


@router.post(
    "",
    response_model=MentorGroupRecord,
    status_code=201,
    summary="Create Mentor Group",
    description=(
        "Create a named group of interns within a batch. "
        "At least one intern must be provided. "
        "Names must be unique per mentor per batch."
    ),
    responses={**_401, **_403, 409: {"description": "Duplicate group name."}},
)
def create_group(
    payload: MentorGroupPayload,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    result = mentor_group_service.create_group(
        db,
        current_user,
        name=payload.name,
        batch_id=payload.batch_id,
        intern_ids=payload.intern_ids,
        mentor_id=payload.mentor_id,
    )
    return MentorGroupRecord(**result)


@router.get(
    "",
    response_model=MentorGroupListResponse,
    summary="List My Groups",
    description="List all groups created by the currently logged-in mentor. Filter by batch with ?batch_id=X.",
    responses={**_401, **_403},
)
def list_groups(
    batch_id: int | None = Query(default=None),
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    groups = mentor_group_service.list_groups(db, current_user, batch_id=batch_id)
    return MentorGroupListResponse(groups=[MentorGroupRecord(**g) for g in groups])


@router.get(
    "/admin/all",
    response_model=MentorGroupListResponse,
    summary="Admin: List All Groups",
    description="Admin-only. Lists all mentor groups across all mentors, grouped by mentor. Filter by batch with ?batch_id=X.",
    responses={**_401, **_403},
)
def admin_list_all(
    batch_id: int | None = Query(default=None),
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    groups = mentor_group_service.admin_list_all_groups(db, current_user, batch_id=batch_id)
    return MentorGroupListResponse(groups=[MentorGroupRecord(**g) for g in groups])


@router.get(
    "/{group_id}",
    response_model=MentorGroupRecord,
    summary="Get Group",
    description="Get a single mentor group by ID, including its full intern list.",
    responses={**_401, **_403, **_404},
)
def get_group(
    group_id: int,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    result = mentor_group_service.get_group(db, current_user, group_id)
    return MentorGroupRecord(**result)


@router.patch(
    "/{group_id}",
    response_model=MentorGroupRecord,
    summary="Update Group",
    description=(
        "Rename a group and/or replace its intern list. "
        "Only the group's owner or an admin can update it. "
        "Providing intern_ids replaces the entire member list."
    ),
    responses={**_401, **_403, **_404, 409: {"description": "Duplicate name or invalid intern."}},
)
def update_group(
    group_id: int,
    payload: MentorGroupUpdatePayload,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    result = mentor_group_service.update_group(
        db,
        current_user,
        group_id=group_id,
        name=payload.name,
        intern_ids=payload.intern_ids,
    )
    return MentorGroupRecord(**result)


@router.delete(
    "/{group_id}",
    status_code=204,
    summary="Delete Group",
    description="Delete a mentor group. Only the owner or an admin can delete it.",
    responses={**_401, **_403, **_404},
)
def delete_group(
    group_id: int,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    mentor_group_service.delete_group(db, current_user, group_id)
