from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy.orm import Session

# pyrefly: ignore [missing-import]
from app.dependencies import get_current_user, get_db

# pyrefly: ignore [missing-import]
from app.schemas.skills import (
    SkillAssessmentBulkPayload,
    SkillAssessmentRecord,
    SkillGrowthResponse,
)
from internship_activity_tracker.application import skill_service
from internship_activity_tracker.application.exceptions import AppError
from internship_activity_tracker.infrastructure.models import User

router = APIRouter(tags=["Skills"])

_401 = {401: {"description": "Corpus login required."}}
_403 = {403: {"description": "Permission denied."}}
_404 = {404: {"description": "User not found."}}
_409 = {409: {"description": "Conflict — assessment already exists (immutable)."}}


@router.post(
    "/assessments/baseline",
    response_model=list[SkillAssessmentRecord],
    summary="Submit Baseline Skill Assessment",
    description=(
        "Submit one or more baseline skill self-assessments for the current intern "
        "or for a specified user (admin/mentor only). "
        "Once submitted, a skill's baseline assessment is immutable."
    ),
    response_description="List of created baseline assessments.",
    responses={**_401, **_403, **_404, **_409},
)
def submit_baseline(
    payload: SkillAssessmentBulkPayload,
    user_id: int | None = Query(
        default=None,
        description="Target user ID. Defaults to the current user. Admin/mentor can specify another user.",
    ),
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    target_id = user_id if user_id is not None else current_user.id
    try:
        results = skill_service.submit_assessments_bulk(
            db,
            current_user,
            target_id,
            [a.model_dump() for a in payload.assessments],
            phase="baseline",
        )
    except AppError as exc:
        raise HTTPException(status_code=exc.status_code, detail=exc.message)
    return [SkillAssessmentRecord(**r) for r in results]


@router.post(
    "/assessments/final",
    response_model=list[SkillAssessmentRecord],
    summary="Submit Final Skill Assessment",
    description=(
        "Submit one or more final skill self-assessments for the current intern "
        "or for a specified user (admin/mentor only). "
        "Once submitted, a skill's final assessment is immutable."
    ),
    response_description="List of created final assessments.",
    responses={**_401, **_403, **_404, **_409},
)
def submit_final(
    payload: SkillAssessmentBulkPayload,
    user_id: int | None = Query(
        default=None,
        description="Target user ID. Defaults to the current user. Admin/mentor can specify another user.",
    ),
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    target_id = user_id if user_id is not None else current_user.id
    try:
        results = skill_service.submit_assessments_bulk(
            db,
            current_user,
            target_id,
            [a.model_dump() for a in payload.assessments],
            phase="final",
        )
    except AppError as exc:
        raise HTTPException(status_code=exc.status_code, detail=exc.message)
    return [SkillAssessmentRecord(**r) for r in results]


@router.get(
    "/assessments",
    response_model=list[SkillAssessmentRecord],
    summary="List Skill Assessments",
    description=(
        "Retrieve all skill assessments for the current user "
        "or for a specified user (admin/mentor only). "
        "Optionally filter by phase (baseline/final)."
    ),
    response_description="List of skill assessments.",
    responses={**_401, **_403, **_404},
)
def list_assessments(
    user_id: int | None = Query(
        default=None,
        description="Target user ID. Defaults to the current user. Admin/mentor can specify another user.",
    ),
    phase: str | None = Query(
        default=None,
        description="Filter by phase: baseline or final.",
    ),
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    target_id = user_id if user_id is not None else current_user.id
    try:
        results = skill_service.get_assessments(db, current_user, target_id, phase=phase)
    except AppError as exc:
        raise HTTPException(status_code=exc.status_code, detail=exc.message)
    return [SkillAssessmentRecord(**r) for r in results]


@router.get(
    "/assessments/growth",
    response_model=SkillGrowthResponse,
    summary="Compute Skill Growth",
    description=(
        "Compute the per-skill delta (baseline → final) and an overall growth summary "
        "for the current user or for a specified user (admin/mentor only). "
        "Available to the intern, their faculty, mentor, and Incharge."
    ),
    response_description="Per-skill deltas and growth summary.",
    responses={**_401, **_403, **_404},
)
def get_skill_growth(
    user_id: int | None = Query(
        default=None,
        description="Target user ID. Defaults to the current user. Admin/mentor can specify another user.",
    ),
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    target_id = user_id if user_id is not None else current_user.id
    try:
        result = skill_service.compute_skill_growth(db, current_user, target_id)
    except AppError as exc:
        raise HTTPException(status_code=exc.status_code, detail=exc.message)
    return SkillGrowthResponse(**result)
