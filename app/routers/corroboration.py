from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy import select
from sqlalchemy.orm import Session

# pyrefly: ignore [missing-import]
from app.dependencies import get_corpus_token, get_current_user, get_db, get_gitlab_client

# pyrefly: ignore [missing-import]
from app.schemas.corroboration import (
    CorroborationFlagListResponse,
    CorroborationFlagRecord,
    DismissCorroborationFlagPayload,
    RunUnfiledBlockerCheckResponse,
)
from internship_activity_tracker.application import corroboration_service
from internship_activity_tracker.infrastructure.models import User

router = APIRouter(tags=["Corroboration"])

_401 = {401: {"description": "Login required."}}
_403 = {403: {"description": "You do not have access to this user's corroboration flags."}}
_404 = {404: {"description": "Not found."}}


@router.get(
    "/flags",
    response_model=CorroborationFlagListResponse,
    summary="List Corroboration Flags",
    description=(
        "Lists corroboration flags — discrepancies between self-reported data and objective "
        "GitLab/Corpus activity, surfaced for mentor review. Interns see only their own flags. "
        "Mentors see flags for interns in their assigned batches. Admins see all flags. "
        "Filter by `user_id`, `check_type`, or `resolved`."
    ),
    response_description="Matching corroboration flags.",
    responses={**_401, **_403},
)
def list_corroboration_flags(
    user_id: int | None = Query(default=None, description="Restrict to a specific user's flags."),
    check_type: str | None = Query(default=None, description="Restrict to a specific check type."),
    resolved: bool | None = Query(default=None, description="Filter by resolved status."),
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    flags = corroboration_service.list_flags(
        db, current_user, user_id=user_id, check_type=check_type, resolved=resolved
    )
    return CorroborationFlagListResponse(flags=[CorroborationFlagRecord(**f) for f in flags])


@router.post(
    "/flags/{flag_id}/dismiss",
    response_model=CorroborationFlagRecord,
    summary="Dismiss Corroboration Flag",
    description=(
        "Marks a corroboration flag as resolved, with an optional resolution note. "
        "Restricted to mentors and admins with access to the flagged user."
    ),
    response_description="The updated (resolved) flag.",
    responses={**_401, **_403, **_404},
)
def dismiss_corroboration_flag(
    flag_id: int,
    payload: DismissCorroborationFlagPayload,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    result = corroboration_service.dismiss_flag(db, current_user, flag_id, resolution_note=payload.resolution_note)
    return CorroborationFlagRecord(**result)


@router.post(
    "/users/{corpus_username}/check/unfiled-blocker",
    response_model=RunUnfiledBlockerCheckResponse,
    summary="Run Unfiled-Blocker Check",
    description=(
        "Scans the user's recent standup submissions for a recurring obstacle phrase that was "
        "never followed up with a matching GitLab issue, and persists any new flags "
        "(check_type=unfiled_blocker). Restricted to mentors/admins with access to the user, "
        "or the user themselves. Existing unresolved flags with the same description are reused "
        "rather than duplicated."
    ),
    response_description="Flags found or already on record for this check.",
    responses={**_401, **_403, 404: {"description": "User not found."}},
)
def run_unfiled_blocker_check(
    corpus_username: str,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
    corpus_token: str = Depends(get_corpus_token),
    gitlab_client=Depends(get_gitlab_client),
):
    target = db.scalar(select(User).where(User.corpus_username == corpus_username))
    if target is None:
        raise HTTPException(status_code=404, detail=f"User '{corpus_username}' not found.")
    flags = corroboration_service.run_unfiled_blocker_check(db, current_user, target, corpus_token, gitlab_client)
    return RunUnfiledBlockerCheckResponse(flags=[CorroborationFlagRecord(**f) for f in flags])
