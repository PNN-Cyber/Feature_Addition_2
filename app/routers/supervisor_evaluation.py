"""
Router for /api/supervisor-evaluation.

Endpoints
─────────
GET  /parameters
    Returns the list of valid evaluation parameters with labels and rating options.
    Accessible to any authenticated user.

POST /evaluate
    Mentor or admin submits (or updates) a rating for an intern on a parameter.
    Returns the saved evaluation record.

GET  /intern/{intern_id}
    Returns all evaluation records for an intern.
    • Mentor/Admin  — always allowed.
    • Intern        — may only view their own evaluations.
    Includes supporting engagement signals when a corpus_token is available.

GET  /intern/{intern_id}/signals
    Returns only the supporting engagement signals for the given intern.
    Mentor/Admin only.
"""

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.orm import Session

# pyrefly: ignore [missing-import]
from app.dependencies import get_current_user, get_db, get_optional_corpus_token

# pyrefly: ignore [missing-import]
from app.schemas.supervisor_evaluation import (
    EvaluationParameterInfo,
    EvaluationParametersResponse,
    InterestSignals,
    SupervisorEvaluationCreate,
    SupervisorEvaluationListResponse,
    SupervisorEvaluationRecord,
)
from internship_activity_tracker.application import supervisor_evaluation_service as svc
from internship_activity_tracker.application.exceptions import AppError
from internship_activity_tracker.infrastructure.models import User

router = APIRouter(tags=["Supervisor Evaluation"])

_401 = {401: {"description": "Corpus login required."}}
_403 = {403: {"description": "Insufficient permissions."}}
_404 = {404: {"description": "Resource not found."}}


# ── GET /parameters ────────────────────────────────────────────────────────────


@router.get(
    "/parameters",
    response_model=EvaluationParametersResponse,
    summary="List Evaluation Parameters",
    description=(
        "Returns the list of valid supervisor evaluation parameters, "
        "their human-readable labels, and the allowed rating options. "
        "Accessible to any authenticated user."
    ),
    response_description="List of evaluation parameters with labels and rating scale.",
    # pyrefly: ignore [bad-argument-type]
    responses=_401,
)
def list_parameters(current_user: User = Depends(get_current_user)) -> EvaluationParametersResponse:
    _ = current_user
    raw = svc.get_allowed_parameters()
    return EvaluationParametersResponse(
        parameters=[
            EvaluationParameterInfo(
                parameter=p["parameter"],  # type: ignore[arg-type]
                label=p["label"],  # type: ignore[arg-type]
                rating_options=p["rating_options"],  # type: ignore[arg-type]
            )
            for p in raw
        ]
    )


# ── POST /evaluate ─────────────────────────────────────────────────────────────


@router.post(
    "/evaluate",
    response_model=SupervisorEvaluationRecord,
    summary="Submit Evaluation",
    description=(
        "Mentor or admin submits a supervisor evaluation rating for an intern "
        "on a named parameter. Submitting again on the same (intern, parameter) "
        "updates the existing record (upsert). "
        "Valid parameters: `shows_interest_in_work`. "
        "Valid ratings: `needs_improvement`, `satisfactory`, `good`, `excellent`."
    ),
    response_description="The saved evaluation record.",
    responses={**_401, **_403, **_404, 422: {"description": "Invalid parameter or rating value."}},
)
def submit_evaluation(
    body: SupervisorEvaluationCreate,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> SupervisorEvaluationRecord:
    try:
        row = svc.submit_evaluation(
            db,
            mentor=current_user,
            intern_id=body.intern_id,
            parameter=body.parameter,
            rating=body.rating,
            notes=body.notes,
        )
        db.commit()
    except AppError as exc:
        raise HTTPException(status_code=exc.status_code, detail=exc.message) from exc

    serialised = svc._serialise(row)
    return SupervisorEvaluationRecord(**serialised)


# ── GET /intern/{intern_id} ────────────────────────────────────────────────────


@router.get(
    "/intern/{intern_id}",
    response_model=SupervisorEvaluationListResponse,
    summary="Get Intern Evaluations",
    description=(
        "Returns all supervisor evaluation records for an intern. "
        "Mentors and admins may view any intern. "
        "Interns may only view their own evaluations (read-only). "
        "Supporting engagement signals are included when a Corpus token is available."
    ),
    response_description="All evaluation records for the intern, with supporting signals.",
    responses={**_401, **_403, **_404},
)
def get_intern_evaluations(
    intern_id: int,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
    corpus_token: str | None = Depends(get_optional_corpus_token),
) -> SupervisorEvaluationListResponse:
    # Access control: intern can only see their own
    if current_user.role == "intern" and current_user.id != intern_id:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Interns can only view their own evaluations.",
        )

    rows = svc.get_evaluations_for_intern(db, intern_id)

    # Best-effort signals for shows_interest_in_work
    signals_data: InterestSignals | None = None
    try:
        raw_signals = svc.get_interest_signals(db, intern_id, corpus_token=corpus_token)
        signals_data = InterestSignals(**raw_signals)  # type: ignore[arg-type]
    except Exception:
        signals_data = None

    records: list[SupervisorEvaluationRecord] = []
    for row in rows:
        serialised = svc._serialise(row)
        # Attach signals only to the shows_interest_in_work parameter
        if row.parameter == "shows_interest_in_work":
            serialised["signals"] = signals_data
        records.append(SupervisorEvaluationRecord(**serialised))

    return SupervisorEvaluationListResponse(intern_id=intern_id, evaluations=records)


# ── GET /intern/{intern_id}/signals ───────────────────────────────────────────


@router.get(
    "/intern/{intern_id}/signals",
    response_model=InterestSignals,
    summary="Get Engagement Signals",
    description=(
        "Returns the supporting engagement signals for the 'Shows interest in work' "
        "evaluation parameter for a given intern. "
        "Mentor and admin only. "
        "Signals are best-effort — if Corpus is unavailable some values default to 0."
    ),
    response_description="Engagement signals for the intern.",
    responses={**_401, **_403, **_404},
)
def get_intern_signals(
    intern_id: int,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
    corpus_token: str | None = Depends(get_optional_corpus_token),
) -> InterestSignals:
    if current_user.role not in {"mentor", "admin"}:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Mentor or admin access required.",
        )
    try:
        raw = svc.get_interest_signals(db, intern_id, corpus_token=corpus_token)
        return InterestSignals(**raw)  # type: ignore[arg-type]
    except AppError as exc:
        raise HTTPException(status_code=exc.status_code, detail=exc.message) from exc
