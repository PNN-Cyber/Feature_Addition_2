from fastapi import APIRouter, Depends, status
from sqlalchemy.orm import Session

# pyrefly: ignore [missing-import]
from app.dependencies import get_current_user, get_db

# pyrefly: ignore [missing-import]
from app.schemas.allotment import (
    AllotmentMatchingPreviewRecord,
    AllotmentPreferenceRecord,
    AllotmentPreferenceSubmitPayload,
    AllotmentResultRecord,
    ProjectOpeningCreatePayload,
    ProjectOpeningRecord,
    ProjectOpeningUpdatePayload,
)
from internship_activity_tracker.application import allotment_service
from internship_activity_tracker.infrastructure.models import User

router = APIRouter(prefix="/allotment", tags=["Allotment"])


@router.get("/batches/{batch_id}/openings", response_model=list[ProjectOpeningRecord])
def list_batch_openings(
    batch_id: int,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    return allotment_service.list_project_openings(db, current_user, batch_id)


@router.post("/batches/{batch_id}/openings", response_model=ProjectOpeningRecord, status_code=status.HTTP_201_CREATED)
def create_batch_opening(
    batch_id: int,
    payload: ProjectOpeningCreatePayload,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    return allotment_service.create_project_opening(db, current_user, batch_id, payload.model_dump())


@router.get("/openings/{opening_id}", response_model=ProjectOpeningRecord)
def get_opening(
    opening_id: int,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    return allotment_service.get_project_opening(db, current_user, opening_id)


@router.patch("/openings/{opening_id}", response_model=ProjectOpeningRecord)
def update_opening(
    opening_id: int,
    payload: ProjectOpeningUpdatePayload,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    return allotment_service.update_project_opening(
        db, current_user, opening_id, payload.model_dump(exclude_unset=True)
    )


@router.delete("/openings/{opening_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_opening(
    opening_id: int,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    allotment_service.delete_project_opening(db, current_user, opening_id)
    return None


@router.get("/preferences", response_model=list[AllotmentPreferenceRecord])
def get_my_preferences(
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    return allotment_service.get_my_preferences(db, current_user)


@router.post("/preferences", response_model=list[AllotmentPreferenceRecord])
def submit_my_preferences(
    payload: AllotmentPreferenceSubmitPayload,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    return allotment_service.submit_preferences(db, current_user, payload.opening_ids)


@router.post("/batches/{batch_id}/run", response_model=list[AllotmentMatchingPreviewRecord])
def run_matching(
    batch_id: int,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    return allotment_service.run_allotment_matching(db, current_user, batch_id)


@router.post("/batches/{batch_id}/finalize", response_model=list[AllotmentResultRecord])
def finalize_matching(
    batch_id: int,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    return allotment_service.finalize_allotment(db, current_user, batch_id)
