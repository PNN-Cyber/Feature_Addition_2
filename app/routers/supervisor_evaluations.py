from typing import Any

from fastapi import APIRouter, Depends, Query
from sqlalchemy.orm import Session

# pyrefly: ignore [missing-import]
from app.dependencies import get_current_user, get_db

# pyrefly: ignore [missing-import]
from app.schemas.supervisor_evaluation import (
    SupervisorEvaluationFormResponse,
    SupervisorEvaluationListResponse,
    SupervisorEvaluationParametersResponse,
    SupervisorEvaluationPayload,
    SupervisorEvaluationRecord,
)
from internship_activity_tracker.application import supervisor_evaluation_service
from internship_activity_tracker.infrastructure.models import User

router = APIRouter(tags=["Supervisor Evaluations"])

_401: dict[int | str, dict[str, Any]] = {401: {"description": "Login required."}}
_403: dict[int | str, dict[str, Any]] = {403: {"description": "Access denied."}}
_404: dict[int | str, dict[str, Any]] = {404: {"description": "Supervisor evaluation or intern not found."}}


@router.get(
    "/parameters",
    response_model=SupervisorEvaluationParametersResponse,
    summary="Supervisor Evaluation Parameters",
    description="Returns accepted supervisor evaluation parameter keys, labels, scale, and read-only supporting signals.",
    responses=_401,
)
def list_parameters(current_user: User = Depends(get_current_user)):
    _ = current_user
    return SupervisorEvaluationParametersResponse(parameters=supervisor_evaluation_service.parameter_metadata())


@router.get(
    "/form",
    response_model=SupervisorEvaluationFormResponse,
    summary="Supervisor Evaluation Form Metadata",
    description="Mentor/admin form metadata for the selected intern, including labels and supporting signal descriptors.",
    responses={**_401, **_403, **_404},
)
def get_form(
    intern_id: int = Query(..., description="Intern ID to evaluate."),
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    return SupervisorEvaluationFormResponse(
        **supervisor_evaluation_service.form_for_intern(db, current_user, intern_id)
    )


@router.post(
    "",
    response_model=SupervisorEvaluationRecord,
    status_code=201,
    summary="Create Supervisor Evaluation",
    description="Create a mentor-authored supervisor evaluation using the shared 4-point rubric scale.",
    responses={**_401, **_403, **_404, 409: {"description": "Invalid rating, parameter, or intern state."}},
)
def create_evaluation(
    payload: SupervisorEvaluationPayload,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    return SupervisorEvaluationRecord(
        **supervisor_evaluation_service.create_evaluation(
            db,
            current_user,
            intern_id=payload.intern_id,
            evaluation_date=payload.evaluation_date,
            notes=payload.notes,
            ratings=[item.model_dump() for item in payload.ratings],
        )
    )


@router.get(
    "",
    response_model=SupervisorEvaluationListResponse,
    summary="List Supervisor Evaluations",
    description="Read-only supervisor evaluation list scoped to the current user.",
    responses={**_401, **_403},
)
def list_evaluations(
    intern_id: int | None = Query(default=None, description="Optional intern filter."),
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    return SupervisorEvaluationListResponse(
        evaluations=[
            SupervisorEvaluationRecord(**item)
            for item in supervisor_evaluation_service.list_evaluations(db, current_user, intern_id=intern_id)
        ]
    )


@router.get(
    "/{evaluation_id}",
    response_model=SupervisorEvaluationRecord,
    summary="Get Supervisor Evaluation",
    description="Read-only view for a single supervisor evaluation, including parameter labels and supporting signals.",
    responses={**_401, **_403, **_404},
)
def get_evaluation(
    evaluation_id: int,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    return SupervisorEvaluationRecord(**supervisor_evaluation_service.get_evaluation(db, current_user, evaluation_id))
