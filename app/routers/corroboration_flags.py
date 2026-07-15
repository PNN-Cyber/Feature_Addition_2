from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

from app.dependencies import get_db, get_gitlab_client, require_mentor_or_admin
from app.schemas.corroboration_flags import CorroborationFlagRecord, ResolveFlagPayload
from internship_activity_tracker.application import corroboration_service
from internship_activity_tracker.infrastructure.gitlab.client import GitLabClient
from internship_activity_tracker.infrastructure.models import User

router = APIRouter(prefix="/api/corroboration-flags", tags=["Corroboration Flags"])

_401 = {401: {"description": "Login required."}}
_403 = {403: {"description": "Permission denied."}}
_404 = {404: {"description": "Flag or intern not found."}}


@router.get(
    "/interns/{user_id}",
    response_model=list[CorroborationFlagRecord],
    summary="Get and Run Corroboration Flags for Intern",
    description="Mentor/admin endpoint that runs the corroboration check and returns all flags (resolved and unresolved) for the given intern.",
    responses={**_401, **_403, **_404},
)
def get_flags_for_intern(
    user_id: int,
    db: Session = Depends(get_db),
    gl_client: GitLabClient = Depends(get_gitlab_client),
    current_user: User = Depends(require_mentor_or_admin),
):
    results = corroboration_service.run_worklog_activity_mismatch_check(db, user_id, gl_client)
    return [CorroborationFlagRecord(**flag) for flag in results]


@router.post(
    "/{flag_id}/resolve",
    response_model=CorroborationFlagRecord,
    summary="Resolve Corroboration Flag",
    description="Mentor/admin endpoint to dismiss or resolve an active corroboration flag with an optional resolution note.",
    responses={**_401, **_403, **_404},
)
def resolve_flag(
    flag_id: int,
    payload: ResolveFlagPayload,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_mentor_or_admin),
):
    result = corroboration_service.resolve_corroboration_flag(
        db, current_user, flag_id, resolution_note=payload.resolution_note
    )
    return CorroborationFlagRecord(**result)
