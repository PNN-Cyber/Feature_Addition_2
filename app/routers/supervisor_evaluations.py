from fastapi import APIRouter, Depends, status
from sqlalchemy.orm import Session

# pyrefly: ignore [missing-import]
from app.dependencies import get_current_user, get_db

# pyrefly: ignore [missing-import]
from app.schemas.supervisor_evaluations import (
    SupervisorEvaluationListResponse,
    SupervisorEvaluationParameterMetadata,
    SupervisorEvaluationPayload,
    SupervisorEvaluationRecord,
    SupervisorEvaluationRubricResponse,
)
from internship_activity_tracker.application import supervisor_evaluation_service
from internship_activity_tracker.application.supervisor_evaluation_parameters import RATING_SCALE
from internship_activity_tracker.infrastructure.models import User

router = APIRouter(tags=["Supervisor Evaluations"])

_401 = {401: {"description": "Login required."}}
_403 = {403: {"description": "Permission denied."}}
_404 = {404: {"description": "Evaluation or intern not found."}}


@router.get(
    "/rubric",
    response_model=SupervisorEvaluationRubricResponse,
    summary="Get Supervisor Evaluation Rubric",
    description=(
        "Read-only rubric metadata: the shared 4-point rating scale and, for every behavioral "
        "parameter, its label, description, and the supporting data signals surfaced next to the "
        "rating field to inform (never auto-set) the mentor's judgment. Used to render both the "
        "mentor evaluation form and the read-only view shown to intern/faculty/Incharge."
    ),
    responses={**_401},
)
def get_rubric(
    current_user: User = Depends(get_current_user),
):
    return SupervisorEvaluationRubricResponse(
        rating_scale=list(RATING_SCALE),
        parameters=[
            SupervisorEvaluationParameterMetadata.model_validate(parameter)
            for parameter in supervisor_evaluation_service.list_rubric()
        ],
    )


@router.put(
    "/interns/{user_id}",
    response_model=SupervisorEvaluationRecord,
    status_code=status.HTTP_200_OK,
    summary="Create Or Update Supervisor Evaluation",
    description="Mentor/admin endpoint for the once-per-intern 20-parameter supervisor evaluation rubric.",
    responses={**_401, **_403, **_404, 409: {"description": "Invalid intern or rating payload."}},
)
def upsert_evaluation(
    user_id: int,
    payload: SupervisorEvaluationPayload,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    result = supervisor_evaluation_service.upsert_evaluation(
        db,
        current_user,
        user_id=user_id,
        ratings=payload.ratings,
        overall_performance=payload.overall_performance,
        additional_comments=payload.additional_comments,
    )
    return SupervisorEvaluationRecord(**result)


@router.get(
    "",
    response_model=SupervisorEvaluationListResponse,
    summary="List Supervisor Evaluations",
    description="Admins see all evaluations, mentors see interns in their batches, and interns see their own evaluation.",
    responses={**_401, **_403},
)
def list_evaluations(
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    evaluations = supervisor_evaluation_service.list_evaluations(db, current_user)
    return SupervisorEvaluationListResponse(
        evaluations=[SupervisorEvaluationRecord(**evaluation) for evaluation in evaluations]
    )


@router.get(
    "/interns/{user_id}",
    response_model=SupervisorEvaluationRecord,
    summary="Get Supervisor Evaluation For Intern",
    description="Read-only supervisor evaluation detail by intern user ID.",
    responses={**_401, **_403, **_404},
)
def get_evaluation_for_intern(
    user_id: int,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    result = supervisor_evaluation_service.get_evaluation_for_intern(db, current_user, user_id)
    return SupervisorEvaluationRecord(**result)


@router.get(
    "/{evaluation_id}",
    response_model=SupervisorEvaluationRecord,
    summary="Get Supervisor Evaluation",
    description="Read-only supervisor evaluation detail.",
    responses={**_401, **_403, **_404},
)
def get_evaluation(
    evaluation_id: int,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    result = supervisor_evaluation_service.get_evaluation(db, current_user, evaluation_id)
    return SupervisorEvaluationRecord(**result)
