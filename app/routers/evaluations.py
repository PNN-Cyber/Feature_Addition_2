import os

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session

from app.dependencies import get_current_user, get_db, get_optional_corpus_token
from app.schemas.evaluation import (
    ParameterInfo,
    ParametersListResponse,
    RatingRecord,
    RatingsWithSignalsResponse,
    RatingUpsertPayload,
)
from internship_activity_tracker.application import supervisor_evaluation_service
from internship_activity_tracker.application.auth_service import DEFAULT_GITLAB_URL
from internship_activity_tracker.infrastructure.gitlab.client import GitLabClient
from internship_activity_tracker.infrastructure.models import PARAMETER_LABELS, User

router = APIRouter(tags=["Supervisor Evaluations"])

_401 = {401: {"description": "Login required."}}
_403 = {403: {"description": "Mentor or admin access required."}}
_404 = {404: {"description": "Rating or intern not found."}}


def _gather_data_signals(
    intern_username: str,
    corpus_token: str | None = None,
) -> dict:
    signals: dict = {
        "profile_readme": {"exists": False},
        "mr_quality": {},
        "issue_quality": {},
        "corpus_text_entries_count": 0,
    }

    gitlab_token = os.getenv("GITLAB_TOKEN", "").strip()
    if gitlab_token:
        try:
            client = GitLabClient(DEFAULT_GITLAB_URL, gitlab_token, is_oauth=False)

            from internship_activity_tracker.application.compliance_service import get_gitlab_profile

            profile = get_gitlab_profile(client, intern_username, browser_session=None)
            data = profile.get("data") or {}
            signals["mr_quality"] = data.get("mr_quality") or {}
            signals["issue_quality"] = data.get("issue_quality") or {}

            from internship_activity_tracker.services.profile.service import check_profile_readme

            signals["profile_readme"] = check_profile_readme(client, intern_username)

            client.close()
        except Exception:
            pass

    if corpus_token:
        try:
            from internship_activity_tracker.application.compliance_service import get_corpus_files

            corpus_files = get_corpus_files(corpus_token, intern_username, since=None, until=None)
            text_entries = corpus_files.get("text", []) + corpus_files.get("file", [])
            signals["corpus_text_entries_count"] = len(text_entries)
        except Exception:
            pass

    return signals


@router.get(
    "/parameters",
    response_model=ParametersListResponse,
    summary="List Available Parameters",
    description="Returns all valid evaluation parameters with their labels and the valid rating scale.",
)
def list_parameters():
    params = [ParameterInfo(key=k, label=v) for k, v in sorted(PARAMETER_LABELS.items())]
    return ParametersListResponse(parameters=params)


@router.put(
    "/ratings",
    response_model=RatingRecord,
    status_code=201,
    summary="Upsert Rating",
    description=(
        "Create or update a supervisor evaluation rating for an intern. "
        "Mentor or admin access required. If a rating already exists for the "
        "given (intern_id, parameter_key) pair, it is updated."
    ),
    responses={**_401, **_403, 409: {"description": "Invalid parameter_key or rating."}},
)
def upsert_rating(
    payload: RatingUpsertPayload,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    result = supervisor_evaluation_service.upsert_rating(
        db,
        current_user,
        intern_id=payload.intern_id,
        batch_id=payload.batch_id,
        parameter_key=payload.parameter_key,
        rating=payload.rating,
        note=payload.note,
    )
    return RatingRecord(**result)


@router.get(
    "/ratings/{intern_id}",
    response_model=RatingsWithSignalsResponse,
    summary="Get Ratings for Intern",
    description=(
        "Returns all supervisor evaluation ratings for a given intern, "
        "alongside read-only data signals that inform the ratings. "
        "Mentor, intern (own), and admin access allowed."
    ),
    responses={**_401, **_404},
)
def get_ratings(
    intern_id: int,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
    corpus_token: str | None = Depends(get_optional_corpus_token),
):
    ratings = supervisor_evaluation_service.get_ratings_for_intern(db, current_user, intern_id)

    intern = db.get(User, intern_id)
    intern_username = (intern.gitlab_username or intern.corpus_username) if intern else ""

    signals = _gather_data_signals(intern_username, corpus_token)

    return RatingsWithSignalsResponse(ratings=[RatingRecord(**r) for r in ratings], data_signals=signals)


@router.delete(
    "/ratings/{rating_id}",
    status_code=204,
    summary="Delete Rating",
    description="Delete a supervisor evaluation rating. Only the owning mentor or an admin can delete.",
    responses={**_401, **_403, **_404},
)
def delete_rating(
    rating_id: int,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    supervisor_evaluation_service.delete_rating(db, current_user, rating_id)


@router.get(
    "/interns/{intern_id}/signals",
    summary="Get Data Signals for Intern",
    description=(
        "Returns read-only data signals that inform the writes-effectively evaluation. "
        "Includes profile README status, MR/issue quality metrics, and corpus worklog data."
    ),
    responses={**_401},
)
def get_data_signals(
    intern_id: int,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
    corpus_token: str | None = Depends(get_optional_corpus_token),
):
    intern = db.get(User, intern_id)
    if intern is None:
        raise HTTPException(status_code=404, detail="Intern not found.")
    intern_username = intern.gitlab_username or intern.corpus_username
    return _gather_data_signals(intern_username, corpus_token)
