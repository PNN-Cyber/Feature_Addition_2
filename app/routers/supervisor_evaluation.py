"""
FastAPI router for supervisor evaluation endpoints (issue #66).

Provides:
  POST /api/supervisor-evaluation/{intern_id}/ratings
      — Mentor upserts a rating for one evaluation parameter.

  GET  /api/supervisor-evaluation/{intern_id}/ratings/{parameter_key}
      — Returns the stored rating for a given (intern, parameter) pair.

  GET  /api/supervisor-evaluation/{intern_id}/signals/{parameter_key}
      — Returns read-only aggregated data signals for the parameter.
        Accessible to mentors only; hidden from intern/faculty/incharge views
        (they may only see the finalized summary via the summary endpoint).

  GET  /api/supervisor-evaluation/{intern_id}/summary
      — Returns all finalized ratings for an intern (read-only summary).
        Accessible to all authenticated roles.

Access rules
────────────
* Only mentors and admins may POST/PUT ratings.
* Only mentors and admins may GET the detailed data signals.
* All authenticated roles may GET the finalized rating summary.
"""

from __future__ import annotations

from datetime import datetime, timezone

from fastapi import APIRouter, Depends, HTTPException, Query, Request, status
from sqlalchemy import select
from sqlalchemy.orm import Session

# pyrefly: ignore [missing-import]
from app.dependencies import (
    get_current_user,
    get_db,
    get_optional_corpus_token,
    require_mentor_or_admin,
)

# pyrefly: ignore [missing-import]
from app.schemas.supervisor_evaluation import (
    PerformsDependablySignalsResponse,
    SupervisorRatingRecord,
    SupervisorRatingResponse,
    SupervisorRatingSummary,
    SupervisorRatingUpsertRequest,
)
from internship_activity_tracker.application import supervisor_evaluation_service
from internship_activity_tracker.infrastructure.models import (
    SupervisorEvaluationRating,
    User,
)

router = APIRouter(tags=["Supervisor Evaluation"])

_PARAMETER_LABELS: dict[str, str] = {
    "performs_dependably": "Performs in a dependable manner",
}

_401 = {401: {"description": "Authentication required."}}
_403 = {403: {"description": "Mentor or admin access required."}}
_404 = {404: {"description": "Intern or rating not found."}}

_date_since = Query(
    default=None,
    description="Start date for data signals (YYYY-MM-DD).",
    # pyrefly: ignore [bad-argument-type]
    examples={"default": {"summary": "Example", "value": "2025-06-01"}},
)
_date_until = Query(
    default=None,
    description="End date for data signals (YYYY-MM-DD).",
    # pyrefly: ignore [bad-argument-type]
    examples={"default": {"summary": "Example", "value": "2025-08-31"}},
)


def _get_intern_or_404(db: Session, intern_id: int) -> User:
    """Look up an intern by primary-key ID; raise 404 if not found."""
    user = db.scalar(select(User).where(User.id == intern_id))
    if user is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=f"Intern with id={intern_id} not found.")
    return user


def _rating_to_record(rating: SupervisorEvaluationRating) -> SupervisorRatingRecord:
    """Convert an ORM SupervisorEvaluationRating to a Pydantic response record."""
    return SupervisorRatingRecord(
        id=rating.id,
        intern_id=rating.intern_id,
        evaluator_id=rating.evaluator_id,
        parameter_key=rating.parameter_key,
        parameter_label=_PARAMETER_LABELS.get(rating.parameter_key, rating.parameter_key),
        rating=rating.rating,
        notes=rating.notes,
        created_at=rating.created_at.isoformat() if rating.created_at else "",
        updated_at=rating.updated_at.isoformat() if rating.updated_at else "",
    )


# ── POST — upsert rating ──────────────────────────────────────────────────────


@router.post(
    "/{intern_id}/ratings",
    response_model=SupervisorRatingResponse,
    status_code=status.HTTP_200_OK,
    summary="Upsert Supervisor Rating",
    description=(
        "Create or update a supervisor evaluation rating for an intern on a specific "
        "parameter.  The rating must be one of the 4-point scale values: "
        "``needs_improvement``, ``satisfactory``, ``good``, ``excellent``.\n\n"
        "**Note:** the accompanying data signals (standup rates, commit consistency, "
        "etc.) are read-only informational aids.  The rating stored here reflects "
        "the mentor's own judgment, not an automated calculation."
    ),
    # pyrefly: ignore [bad-argument-type]
    responses={**_401, **_403, **_404},
)
def upsert_supervisor_rating(
    intern_id: int,
    body: SupervisorRatingUpsertRequest,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_mentor_or_admin),
) -> SupervisorRatingResponse:
    """Create or update a supervisor evaluation rating."""
    _get_intern_or_404(db, intern_id)

    # Look for an existing row for this (intern, evaluator, parameter) triplet.
    existing = db.scalar(
        select(SupervisorEvaluationRating).where(
            SupervisorEvaluationRating.intern_id == intern_id,
            SupervisorEvaluationRating.evaluator_id == current_user.id,
            SupervisorEvaluationRating.parameter_key == body.parameter_key,
        )
    )

    if existing is None:
        row = SupervisorEvaluationRating(
            intern_id=intern_id,
            evaluator_id=current_user.id,
            parameter_key=body.parameter_key,
            rating=body.rating,
            notes=body.notes,
        )
        db.add(row)
        db.flush()
        message = "Rating created."
    else:
        existing.rating = body.rating
        existing.notes = body.notes
        existing.updated_at = datetime.now(timezone.utc)
        row = existing
        message = "Rating updated."

    db.commit()
    db.refresh(row)

    return SupervisorRatingResponse(message=message, rating=_rating_to_record(row))


# ── GET — retrieve a single rating ────────────────────────────────────────────


@router.get(
    "/{intern_id}/ratings/{parameter_key}",
    response_model=SupervisorRatingRecord,
    summary="Get Supervisor Rating",
    description=(
        "Retrieve the stored supervisor evaluation rating for a given intern and "
        "parameter key.  Returns 404 if no rating has been submitted yet."
    ),
    # pyrefly: ignore [bad-argument-type]
    responses={**_401, **_403, **_404},
)
def get_supervisor_rating(
    intern_id: int,
    parameter_key: str,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_mentor_or_admin),
) -> SupervisorRatingRecord:
    """Get a specific supervisor evaluation rating."""
    _get_intern_or_404(db, intern_id)

    row = db.scalar(
        select(SupervisorEvaluationRating).where(
            SupervisorEvaluationRating.intern_id == intern_id,
            SupervisorEvaluationRating.evaluator_id == current_user.id,
            SupervisorEvaluationRating.parameter_key == parameter_key,
        )
    )
    if row is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"No rating found for intern_id={intern_id}, parameter_key='{parameter_key}'.",
        )
    return _rating_to_record(row)


# ── GET — data signals (mentor/admin only) ────────────────────────────────────


@router.get(
    "/{intern_id}/signals/{parameter_key}",
    response_model=PerformsDependablySignalsResponse,
    summary="Get Data Signals for Evaluation Parameter",
    description=(
        "Return read-only aggregated data signals to help the mentor rate an intern "
        "on the given evaluation parameter.  Currently supported: "
        "``performs_dependably``.\n\n"
        "**Access:** Mentors and admins only.  Interns, faculty, and incharge roles "
        "should not see detailed signals — only the finalized summary via "
        "``GET /{intern_id}/summary``.\n\n"
        "**STRICT READ-ONLY:** The signals returned here are informational only and "
        "MUST NOT be used to auto-calculate or auto-set the rating."
    ),
    # pyrefly: ignore [bad-argument-type]
    responses={**_401, **_403, **_404, 422: {"description": "Unsupported parameter_key."}},
)
def get_evaluation_signals(
    intern_id: int,
    parameter_key: str,
    request: Request,
    since: str | None = _date_since,
    until: str | None = _date_until,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_mentor_or_admin),
    corpus_token: str | None = Depends(get_optional_corpus_token),
) -> PerformsDependablySignalsResponse:
    """Get read-only data signals for an evaluation parameter."""
    if parameter_key != "performs_dependably":
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail=f"Unsupported parameter_key '{parameter_key}'.  Currently supported: 'performs_dependably'.",
        )

    intern = _get_intern_or_404(db, intern_id)
    corpus_username = intern.corpus_username
    gitlab_username = intern.gitlab_username

    # Build a GitLab client only if the current user has a session with GitLab connected.
    # If not available, the service gracefully returns stub/partial data.
    gitlab_client = None
    try:
        from app.session_store import get_session  # pyrefly: ignore [missing-import]
        from internship_activity_tracker.application.auth_service import DEFAULT_GITLAB_URL
        from internship_activity_tracker.infrastructure.gitlab.client import GitLabClient

        browser_session = get_session(request)
        if browser_session and browser_session.gitlab_token:
            gitlab_client = GitLabClient(
                browser_session.gitlab_url or DEFAULT_GITLAB_URL,
                browser_session.gitlab_token,
                is_oauth=browser_session.gitlab_auth_type == "oauth",
            )
    except Exception:
        pass

    try:
        signals = supervisor_evaluation_service.get_performs_dependably_signals(
            intern_corpus_username=corpus_username,
            intern_gitlab_username=gitlab_username,
            db=db,
            corpus_token=corpus_token,
            gitlab_client=gitlab_client,
            since=since,
            until=until,
        )
    finally:
        if gitlab_client is not None:
            try:
                gitlab_client.close()
            except Exception:
                pass

    return PerformsDependablySignalsResponse(**signals)


# ── GET — finalized summary (all roles) ───────────────────────────────────────


@router.get(
    "/{intern_id}/summary",
    response_model=list[SupervisorRatingSummary],
    summary="Get Evaluation Rating Summary",
    description=(
        "Return all finalized supervisor evaluation ratings for an intern as a "
        "read-only summary.  Accessible to all authenticated roles (intern, faculty, "
        "incharge, mentor, admin).\n\n"
        "**Note:** Detailed data signals are NOT included in this response.  Only "
        "the mentor/admin-facing signals endpoint returns those."
    ),
    # pyrefly: ignore [bad-argument-type]
    responses={**_401, **_404},
)
def get_evaluation_summary(
    intern_id: int,
    db: Session = Depends(get_db),
    _current_user: User = Depends(get_current_user),
) -> list[SupervisorRatingSummary]:
    """Get finalized evaluation rating summary for an intern (read-only, all roles)."""
    _get_intern_or_404(db, intern_id)

    rows = db.scalars(
        select(SupervisorEvaluationRating).where(
            SupervisorEvaluationRating.intern_id == intern_id,
        )
    ).all()

    return [
        SupervisorRatingSummary(
            parameter_key=row.parameter_key,
            parameter_label=_PARAMETER_LABELS.get(row.parameter_key, row.parameter_key),
            rating=row.rating,
            notes=row.notes,
        )
        for row in rows
    ]
