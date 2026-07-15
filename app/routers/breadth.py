from __future__ import annotations

from typing import Optional

from fastapi import APIRouter, Depends, HTTPException, Query, status

# pyrefly: ignore [missing-import]
from app.dependencies import get_corpus_token, get_current_user, get_db, get_gitlab_client, get_optional_moodle_token

# pyrefly: ignore [missing-import]
from app.schemas.breadth import (
    CodeBreadthResponse,
    CombinedBreadthResponse,
    CorpusBreadthResponse,
    LearningBreadthResponse,
    OrgActivityBreadthResponse,
)
from internship_activity_tracker.application import breadth_service
from internship_activity_tracker.infrastructure.corpus.client import CorpusClient
from internship_activity_tracker.infrastructure.models import User
from internship_activity_tracker.infrastructure.moodle.client import MoodleClient

router = APIRouter(tags=["Breadth"])

_401 = {401: {"description": "Corpus login required."}}


def _parse_ids(raw: str | None) -> list[int]:
    if not raw:
        return []
    return [int(item.strip()) for item in raw.split(",") if item.strip().isdigit()]


@router.get(
    "/org-activities",
    response_model=OrgActivityBreadthResponse,
    summary="Get Org-Activity Breadth",
    description=(
        "distinct_org_activities_participated — hackathon submissions + distinct Activity Point "
        "Programme activity_key entries. Currently always 0 — hackathons (#29-#32) and the "
        "Activity Point Programme (#61) aren't implemented in this codebase yet; this endpoint "
        "and aggregation are ready to return real numbers once they land."
    ),
    # pyrefly: ignore [bad-argument-type]
    responses=_401,
)
def get_org_activities(
    user_id: Optional[int] = Query(default=None, description="Mentor/admin only — defaults to the caller."),
    db=Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    return OrgActivityBreadthResponse(**breadth_service.get_org_activity_breadth(db, current_user, user_id))


@router.get(
    "/code",
    response_model=CodeBreadthResponse,
    summary="Get Code Breadth",
    description=(
        "distinct_projects_contributed_to — GitLab projects contributed to beyond the primary team "
        "project(s). Pass primary_project_ids (comma-separated) to exclude the intern's assigned "
        "project(s); there's no stored primary-project link on Batch/Team, same as /batches/resolve-projects."
    ),
    # pyrefly: ignore [bad-argument-type]
    responses=_401,
)
def get_code_breadth(
    user_id: Optional[int] = Query(default=None, description="Mentor/admin only — defaults to the caller."),
    primary_project_ids: Optional[str] = Query(
        default=None, description="Comma-separated GitLab project IDs to exclude."
    ),
    db=Depends(get_db),
    gl_client=Depends(get_gitlab_client),
    current_user: User = Depends(get_current_user),
):
    return CodeBreadthResponse(
        **breadth_service.get_code_breadth(db, current_user, gl_client, user_id, _parse_ids(primary_project_ids))
    )


@router.get(
    "/corpus",
    response_model=CorpusBreadthResponse,
    summary="Get Corpus Breadth",
    description=(
        "distinct_corpus_content_categories — Corpus content-type variety beyond standup-audio, "
        "reusing the same fetch already used by the Corpus compliance-files view (no new API calls)."
    ),
    # pyrefly: ignore [bad-argument-type]
    responses=_401,
)
def get_corpus_breadth(
    user_id: Optional[int] = Query(default=None, description="Mentor/admin only — defaults to the caller."),
    since: Optional[str] = Query(default=None),
    until: Optional[str] = Query(default=None),
    db=Depends(get_db),
    corpus_token: str = Depends(get_corpus_token),
    current_user: User = Depends(get_current_user),
):
    client = CorpusClient()
    client.token = corpus_token
    return CorpusBreadthResponse(**breadth_service.get_corpus_breadth(db, current_user, client, user_id, since, until))


@router.get(
    "/learning",
    response_model=LearningBreadthResponse,
    summary="Get Learning Breadth",
    description=(
        "distinct_courses_beyond_required — Moodle courses enrolled in beyond MOODLE_TRAINING_COURSE_IDS. "
        "Requires a Moodle login (POST /api/v1/moodle/login) first."
    ),
    responses={
        **_401,
        401: {"description": "Moodle login required."},
        404: {"description": "No Moodle account found for this user's email(s)."},
    },
)
def get_learning_breadth(
    user_id: Optional[int] = Query(default=None, description="Mentor/admin only — defaults to the caller."),
    db=Depends(get_db),
    moodle_token: str = Depends(get_optional_moodle_token),
    current_user: User = Depends(get_current_user),
):
    if not moodle_token:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Moodle login required.")
    client = MoodleClient()
    client.token = moodle_token
    return LearningBreadthResponse(**breadth_service.get_learning_breadth(db, current_user, client, user_id))


@router.get(
    "/combined",
    response_model=CombinedBreadthResponse,
    summary="Get Combined Contribution-Breadth Score",
    description=(
        "contribution_breadth_score — sums code + corpus + learning + org-activity breadth. Descriptive, "
        "not a target to game (per issue #105) — a missing GitLab/Corpus/Moodle login degrades that one "
        "dimension to 0 rather than failing the whole score."
    ),
    # pyrefly: ignore [bad-argument-type]
    responses=_401,
)
def get_combined_breadth(
    user_id: Optional[int] = Query(default=None, description="Mentor/admin only — defaults to the caller."),
    primary_project_ids: Optional[str] = Query(
        default=None, description="Comma-separated GitLab project IDs to exclude."
    ),
    db=Depends(get_db),
    gl_client=Depends(get_gitlab_client),
    corpus_token: str = Depends(get_corpus_token),
    moodle_token: Optional[str] = Depends(get_optional_moodle_token),
    current_user: User = Depends(get_current_user),
):
    corpus_client = CorpusClient()
    corpus_client.token = corpus_token
    moodle_client = None
    if moodle_token:
        moodle_client = MoodleClient()
        moodle_client.token = moodle_token

    return CombinedBreadthResponse(
        **breadth_service.get_combined_breadth(
            db,
            current_user,
            user_id=user_id,
            gl_client=gl_client,
            corpus_client=corpus_client,
            moodle_client=moodle_client,
            primary_project_ids=_parse_ids(primary_project_ids),
        )
    )
