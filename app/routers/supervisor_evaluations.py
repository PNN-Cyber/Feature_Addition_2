from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

# pyrefly: ignore [missing-import]
from app.dependencies import get_current_user, get_db

# pyrefly: ignore [missing-import]
from app.schemas.supervisor_evaluation import (
    SupervisorEvaluationParameterListResponse,
    SupervisorEvaluationParameterRecord,
    SupervisorEvaluationRatingListResponse,
    SupervisorEvaluationRatingPayload,
    SupervisorEvaluationRatingRecord,
)
from internship_activity_tracker.application import supervisor_evaluation
from internship_activity_tracker.infrastructure.models import User

router = APIRouter(tags=["Supervisor Evaluations"])

_401 = {401: {"description": "Login required."}}
_403 = {403: {"description": "Access denied."}}
_404 = {404: {"description": "Intern not found."}}
_422 = {422: {"description": "Invalid parameter key, rating, or intern target."}}


@router.get(
    "/parameters",
    response_model=SupervisorEvaluationParameterListResponse,
    summary="List Supervisor Evaluation Parameters",
    description="Returns the supported manual supervisor evaluation parameters and their rating scale.",
    responses={**_401},
)
def list_parameters(current_user: User = Depends(get_current_user)):
    del current_user
    return SupervisorEvaluationParameterListResponse(
        parameters=[
            SupervisorEvaluationParameterRecord(**parameter) for parameter in supervisor_evaluation.list_parameters()
        ]
    )


@router.post(
    "/ratings",
    response_model=SupervisorEvaluationRatingRecord,
    status_code=201,
    summary="Submit Supervisor Evaluation Rating",
    description="Mentors manually submit or update a rating for an intern in one supported evaluation parameter.",
    responses={**_401, **_403, **_404, **_422},
)
def submit_rating(
    payload: SupervisorEvaluationRatingPayload,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    result = supervisor_evaluation.submit_rating(
        db,
        current_user,
        intern_id=payload.intern_id,
        parameter_key=payload.parameter_key,
        rating=payload.rating,
    )
    return SupervisorEvaluationRatingRecord(**result)


@router.get(
    "/interns/{intern_id}/ratings",
    response_model=SupervisorEvaluationRatingListResponse,
    summary="List Intern Supervisor Evaluation Ratings",
    description="Read-only supervisor evaluation ratings for the intern, visible to that intern and authorized mentors/admins.",
    responses={**_401, **_403, **_404, **_422},
)
def list_intern_ratings(
    intern_id: int,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    ratings = supervisor_evaluation.list_ratings_for_intern(db, current_user, intern_id)
    return SupervisorEvaluationRatingListResponse(
        ratings=[SupervisorEvaluationRatingRecord(**rating) for rating in ratings]
    )
