from fastapi import APIRouter, Depends, Query
from sqlalchemy.orm import Session

# pyrefly: ignore [missing-import]
from app.dependencies import get_current_user, get_db

# pyrefly: ignore [missing-import]
from app.schemas.skill_assessment import (
    SkillAssessmentListResponse,
    SkillAssessmentPayload,
    SkillAssessmentRecord,
    SkillGrowthResponse,
)
from internship_activity_tracker.application import skill_assessment_service
from internship_activity_tracker.infrastructure.models import User

router = APIRouter(tags=["Skill Assessments"])

_401 = {401: {"description": "Login required."}}
_403 = {403: {"description": "You do not have permission for this assessment."}}
_404 = {404: {"description": "User not found."}}


@router.post(
    "",
    response_model=SkillAssessmentListResponse,
    status_code=201,
    summary="Submit a Phase Assessment",
    description=(
        "Submit a whole phase's self-assessment (baseline or final) as one immutable unit. "
        "An intern submits their own; an admin may submit on behalf of an intern via `user_id`. "
        "Once a phase is submitted it is locked and cannot be changed."
    ),
    responses={**_401, **_403, **_404, 409: {"description": "This phase has already been submitted."}},
)
def submit_assessment(
    payload: SkillAssessmentPayload,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    rows = skill_assessment_service.submit_phase_assessment(
        db,
        current_user,
        phase=payload.phase,
        ratings=[r.model_dump() for r in payload.ratings],
        user_id=payload.user_id,
    )
    return SkillAssessmentListResponse(assessments=[SkillAssessmentRecord(**r) for r in rows])


@router.get(
    "/{user_id}",
    response_model=SkillAssessmentListResponse,
    summary="List a User's Assessments",
    description=(
        "List an intern's raw skill assessments. Optionally filter to one phase with `?phase=baseline|final`. "
        "Visible to the intern, their mentor, and an admin (Incharge)."
    ),
    responses={**_401, **_403},
)
def list_assessments(
    user_id: int,
    phase: str | None = Query(default=None, description="Filter to 'baseline' or 'final'."),
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    rows = skill_assessment_service.list_assessments(db, current_user, user_id, phase=phase)
    return SkillAssessmentListResponse(assessments=[SkillAssessmentRecord(**r) for r in rows])


@router.get(
    "/{user_id}/growth",
    response_model=SkillGrowthResponse,
    summary="Baseline vs. Final Growth",
    description=(
        "Per-skill delta (baseline level → final level) plus an overall growth summary "
        "(skills improved / unchanged / declined / newly added). "
        "Visible to the intern, their mentor, and an admin (Incharge)."
    ),
    responses={**_401, **_403, **_404},
)
def skill_growth(
    user_id: int,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    result = skill_assessment_service.compute_skill_growth(db, current_user, user_id)
    return SkillGrowthResponse(**result)
