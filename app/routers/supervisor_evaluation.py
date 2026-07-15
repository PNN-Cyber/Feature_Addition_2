"""
Supervisor Evaluation Router — Issue #72.

Endpoints
─────────
  POST   /api/supervisor-evaluations/           Submit or update evaluation (mentor only)
  GET    /api/supervisor-evaluations/parameters List registered evaluation parameters
  GET    /api/supervisor-evaluations/intern/{intern_id}
                                                List all evaluations for an intern
  GET    /api/supervisor-evaluations/batch/{batch_id}
                                                List all evaluations for a batch (mentor/admin)
  GET    /api/supervisor-evaluations/{intern_id}/{mentor_id}/{batch_id}
                                                Get a specific evaluation
  GET    /api/supervisor-evaluations/{intern_id}/signals
                                                Get supporting signals for an intern (read-only)
"""

from __future__ import annotations

from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

# pyrefly: ignore [missing-import]
from app.dependencies import get_current_user, get_db, require_mentor_or_admin

# pyrefly: ignore [missing-import]
from app.schemas.evaluation import (
    EvaluationResponse,
    ParameterInfo,
    SubmitEvaluationRequest,
    SupportingSignalsResponse,
)
from internship_activity_tracker.application import evaluation_service
from internship_activity_tracker.infrastructure.models import User

router = APIRouter(tags=["Supervisor Evaluation"])

_401 = {401: {"description": "Corpus login required."}}
_403 = {403: {"description": "Insufficient permissions."}}
_404 = {404: {"description": "Resource not found."}}
_422 = {422: {"description": "Validation error — invalid parameter_key or rating."}}


# ── Parameter registry ────────────────────────────────────────────────────────


@router.get(
    "/parameters",
    response_model=list[ParameterInfo],
    summary="List Evaluation Parameters",
    description=(
        "Returns all registered supervisor evaluation parameters with their display labels "
        "and descriptions. Use this endpoint to build the evaluation form dynamically."
    ),
    # pyrefly: ignore [bad-argument-type]
    responses=_401,
)
def list_parameters(
    _current_user: User = Depends(get_current_user),
) -> list[dict]:
    """Return the full parameter registry."""
    return evaluation_service.get_supported_parameters()


# ── Submit / Update evaluation ────────────────────────────────────────────────


@router.post(
    "/",
    response_model=EvaluationResponse,
    summary="Submit or Update Evaluation",
    description=(
        "Create or update a mentor's evaluation for an intern within a batch. "
        "**Mentor only.** Calling this endpoint again with the same (intern_id, batch_id) "
        "updates the existing evaluation (upsert semantics).\n\n"
        "**Accepted parameter keys:** `shows_initiative`\n\n"
        "**Accepted ratings:** `needs_improvement`, `satisfactory`, `good`, `excellent`"
    ),
    # pyrefly: ignore [bad-argument-type]
    responses={**_401, **_403, **_404, **_422},
)
def submit_evaluation(
    body: SubmitEvaluationRequest,
    current_user: User = Depends(require_mentor_or_admin),
    db: Session = Depends(get_db),
) -> dict:
    """Submit or update a supervisor evaluation (mentor only)."""
    return evaluation_service.submit_evaluation(
        session=db,
        actor=current_user,
        intern_id=body.intern_id,
        batch_id=body.batch_id,
        ratings=[r.model_dump() for r in body.ratings],
    )


# ── Read endpoints ────────────────────────────────────────────────────────────


@router.get(
    "/intern/{intern_id}",
    response_model=list[EvaluationResponse],
    summary="List Evaluations for Intern",
    description=(
        "Return all mentor evaluations for a given intern. "
        "Accessible by the intern themselves, their mentors, faculty, and admins."
    ),
    # pyrefly: ignore [bad-argument-type]
    responses={**_401, **_404},
)
def list_evaluations_for_intern(
    intern_id: int,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> list[dict]:
    """Return all evaluations for a given intern (read-only for all roles)."""
    return evaluation_service.list_evaluations_for_intern(
        session=db,
        actor=current_user,
        intern_id=intern_id,
    )


@router.get(
    "/batch/{batch_id}",
    response_model=list[EvaluationResponse],
    summary="List Evaluations for Batch",
    description="Return all mentor evaluations for an entire batch. Mentor and admin only.",
    # pyrefly: ignore [bad-argument-type]
    responses={**_401, **_403, **_404},
)
def list_evaluations_for_batch(
    batch_id: int,
    current_user: User = Depends(require_mentor_or_admin),
    db: Session = Depends(get_db),
) -> list[dict]:
    """Return all evaluations in a batch (mentor/admin only)."""
    return evaluation_service.list_evaluations_for_batch(
        session=db,
        actor=current_user,
        batch_id=batch_id,
    )


@router.get(
    "/{intern_id}/{mentor_id}/{batch_id}",
    response_model=EvaluationResponse,
    summary="Get Specific Evaluation",
    description=(
        "Return a specific mentor's evaluation for an intern in a batch. Read-only for all authenticated users."
    ),
    responses={**_401, **_404},
)
def get_evaluation(
    intern_id: int,
    mentor_id: int,
    batch_id: int,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> dict:
    """Get a specific evaluation (any authenticated user)."""
    return evaluation_service.get_evaluation(
        session=db,
        actor=current_user,
        intern_id=intern_id,
        mentor_id=mentor_id,
        batch_id=batch_id,
    )


@router.get(
    "/{intern_id}/signals",
    response_model=SupportingSignalsResponse,
    summary="Get Supporting Signals",
    description=(
        "Return read-only advisory signals for an intern from Corpus, GitLab, and Learning. "
        "These signals help the mentor assess initiative but **never** auto-populate the rating. "
        "The mentor remains solely responsible for selecting the rating."
    ),
    responses={**_401, **_404},
)
def get_supporting_signals(
    intern_id: int,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> dict:
    """Return read-only advisory signals for initiative assessment."""
    return evaluation_service.get_supporting_signals(
        session=db,
        actor=current_user,
        intern_id=intern_id,
    )
