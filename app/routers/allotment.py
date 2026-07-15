from fastapi import APIRouter, Depends, Query
from sqlalchemy.orm import Session

# pyrefly: ignore [missing-import]
from app.dependencies import get_current_user, get_db

# pyrefly: ignore [missing-import]
from app.schemas.allotment import (
    AllotmentPreferenceListResponse,
    AllotmentPreferencePayload,
    AllotmentPreferenceRecord,
    AllotmentPreviewRecord,
    AllotmentPreviewResponse,
    AllotmentResultListResponse,
    AllotmentResultRecord,
    ProjectOpeningListResponse,
    ProjectOpeningPayload,
    ProjectOpeningRecord,
    ProjectOpeningUpdatePayload,
)
from internship_activity_tracker.application import allotment_service
from internship_activity_tracker.infrastructure.models import User

router = APIRouter(tags=["Allotment"])

_401 = {401: {"description": "Login required."}}
_403 = {403: {"description": "Permission denied."}}
_404 = {404: {"description": "Project opening not found."}}


@router.post(
    "/openings",
    response_model=ProjectOpeningRecord,
    status_code=201,
    summary="Create Project Opening",
    responses={**_401, **_403},
)
def create_opening(
    payload: ProjectOpeningPayload,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    result = allotment_service.create_opening(
        db,
        current_user,
        batch_id=payload.batch_id,
        title=payload.title,
        description=payload.description,
        required_skills=payload.required_skills,
        capacity=payload.capacity,
    )
    return ProjectOpeningRecord(**result)


@router.get(
    "/openings",
    response_model=ProjectOpeningListResponse,
    summary="List Project Openings",
    responses=_401,
)
def list_openings(
    batch_id: int | None = Query(default=None),
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    openings = allotment_service.list_openings(db, current_user, batch_id=batch_id)
    return ProjectOpeningListResponse(openings=[ProjectOpeningRecord(**opening) for opening in openings])


@router.patch(
    "/openings/{opening_id}",
    response_model=ProjectOpeningRecord,
    summary="Update Project Opening",
    responses={**_401, **_403, **_404},
)
def update_opening(
    opening_id: int,
    payload: ProjectOpeningUpdatePayload,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    result = allotment_service.update_opening(
        db,
        current_user,
        opening_id,
        title=payload.title,
        description=payload.description,
        required_skills=payload.required_skills,
        capacity=payload.capacity,
    )
    return ProjectOpeningRecord(**result)


@router.delete(
    "/openings/{opening_id}",
    status_code=204,
    summary="Delete Project Opening",
    responses={**_401, **_403, **_404},
)
def delete_opening(
    opening_id: int,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    allotment_service.delete_opening(db, current_user, opening_id)


@router.put(
    "/preferences",
    response_model=AllotmentPreferenceListResponse,
    summary="Submit Ranked Project Preferences",
    responses={**_401, **_403},
)
def submit_preferences(
    payload: AllotmentPreferencePayload,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    preferences = allotment_service.submit_preferences(db, current_user, opening_ids=payload.opening_ids)
    return AllotmentPreferenceListResponse(
        preferences=[AllotmentPreferenceRecord(**preference) for preference in preferences]
    )


@router.get(
    "/preferences/me",
    response_model=AllotmentPreferenceListResponse,
    summary="List My Project Preferences",
    responses=_401,
)
def list_my_preferences(
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    preferences = allotment_service.list_my_preferences(db, current_user)
    return AllotmentPreferenceListResponse(
        preferences=[AllotmentPreferenceRecord(**preference) for preference in preferences]
    )


@router.post(
    "/batches/{batch_id}/preview",
    response_model=AllotmentPreviewResponse,
    summary="Preview Batch Allotment",
    responses={**_401, **_403},
)
def preview_allotment(
    batch_id: int,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    results = allotment_service.compute_allotment(db, current_user, batch_id=batch_id)
    return AllotmentPreviewResponse(results=[AllotmentPreviewRecord(**result) for result in results])


@router.post(
    "/batches/{batch_id}/finalize",
    response_model=AllotmentResultListResponse,
    summary="Finalize Batch Allotment",
    responses={**_401, **_403},
)
def finalize_allotment(
    batch_id: int,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    results = allotment_service.finalize_allotment(db, current_user, batch_id=batch_id)
    return AllotmentResultListResponse(results=[AllotmentResultRecord(**result) for result in results])


@router.get(
    "/results",
    response_model=AllotmentResultListResponse,
    summary="List Allotment Results",
    responses=_401,
)
def list_results(
    batch_id: int | None = Query(default=None),
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    results = allotment_service.list_results(db, current_user, batch_id=batch_id)
    return AllotmentResultListResponse(results=[AllotmentResultRecord(**result) for result in results])
