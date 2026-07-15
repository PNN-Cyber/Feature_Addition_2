from typing import Optional

from fastapi import APIRouter, Depends, Query
from sqlalchemy.orm import Session

# pyrefly: ignore [missing-import]
from app.dependencies import get_current_user, get_db, require_mentor_or_admin
from app.schemas.skills import (
    SkillAssessmentBulkPayload,
    SkillAssessmentPayload,
    SkillAssessmentResponse,
    SkillGrowthResponse,
)
from internship_activity_tracker.application import skill_service
from internship_activity_tracker.infrastructure.models import User

router = APIRouter(tags=["Skills"])

_401 = {401: {"description": "Corpus login required."}}
_403 = {403: {"description": "Mentor or admin access required."}}
_409 = {409: {"description": "Assessment already submitted for this phase — immutable."}}


@router.post(
    "/assessments/baseline",
    response_model=list[SkillAssessmentResponse] | SkillAssessmentResponse,
    summary="Submit baseline assessment(s)",
    description=(
        "Submit one or more skill assessments for the baseline phase. "
        "Once submitted, a (user_id, skill_name, baseline) triplet is immutable."
    ),
    responses={**_401, **_403, **_409},
)
def submit_baseline(
    body: SkillAssessmentPayload | SkillAssessmentBulkPayload,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_mentor_or_admin),
):
    return _handle_submit(db, current_user, body, "baseline")


@router.post(
    "/assessments/final",
    response_model=list[SkillAssessmentResponse] | SkillAssessmentResponse,
    summary="Submit final assessment(s)",
    description=(
        "Submit one or more skill assessments for the final phase. "
        "Once submitted, a (user_id, skill_name, final) triplet is immutable."
    ),
    responses={**_401, **_403, **_409},
)
def submit_final(
    body: SkillAssessmentPayload | SkillAssessmentBulkPayload,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_mentor_or_admin),
):
    return _handle_submit(db, current_user, body, "final")


def _handle_submit(
    db: Session,
    actor: User,
    body: SkillAssessmentPayload | SkillAssessmentBulkPayload,
    phase: str,
):
    if isinstance(body, SkillAssessmentBulkPayload):
        assessments = [
            {"user_id": a.user_id, "skill_name": a.skill_name, "proficiency": a.proficiency} for a in body.assessments
        ]
        return skill_service.submit_assessments_bulk(db, actor, assessments=assessments, phase=phase)
    return skill_service.submit_assessment(
        db,
        actor,
        user_id=body.user_id,
        skill_name=body.skill_name,
        proficiency=body.proficiency,
        phase=phase,
    )


@router.get(
    "/assessments",
    response_model=list[SkillAssessmentResponse],
    summary="List assessments",
    description="List skill assessments with optional phase and user_id filters.",
    responses=_401,
)
def list_assessments(
    phase: Optional[str] = Query(None, description="Filter by phase: 'baseline' or 'final'."),
    user_id: Optional[int] = Query(None, description="Filter by user ID."),
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    return skill_service.get_assessments(db, current_user, user_id=user_id, phase=phase)


@router.get(
    "/assessments/growth",
    response_model=SkillGrowthResponse,
    summary="Skill growth report",
    description=(
        "Compare baseline vs final assessments for a given user. "
        "Returns per-skill deltas and summary counts (improved, unchanged, new, missing)."
    ),
    responses=_401,
)
def skill_growth(
    user_id: int = Query(..., description="The intern to compute growth for."),
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    return skill_service.compute_skill_growth(db, current_user, user_id=user_id)
