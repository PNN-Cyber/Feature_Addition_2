from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.orm import Session

# pyrefly: ignore [missing-import]
from app.dependencies import get_allowed_gitlab_usernames, get_db, get_gitlab_client, require_mentor_or_admin

# pyrefly: ignore [missing-import]
from app.schemas.leaderboard import (
    BatchMembersResponse,
    LeaderboardAnalyzeRequest,
    LeaderboardAnalyzeResponse,
    TeamResult,
    TeamsListResponse,
)
from internship_activity_tracker.application import leaderboard_service
from internship_activity_tracker.application.access import can_access_batch
from internship_activity_tracker.infrastructure.models import User

router = APIRouter(tags=["Leaderboard"])

_401 = {401: {"description": "Corpus login required."}}
_403 = {403: {"description": "Mentor or admin access required."}}


@router.get(
    "/teams",
    response_model=TeamsListResponse,
    summary="List Teams for Leaderboard",
    description=(
        "Returns the list of teams configured in the system, formatted for the leaderboard UI. "
        "Each team includes its name, batch, and current members. Mentor/admin only."
    ),
    response_description="List of teams with member lists.",
    responses={**_401, **_403},
)
def list_teams(
    db: Session = Depends(get_db),
    current_user: User = Depends(require_mentor_or_admin),
) -> TeamsListResponse:
    return TeamsListResponse(teams=leaderboard_service.list_teams_for_leaderboard(db, current_user))


@router.post(
    "/analyze",
    response_model=LeaderboardAnalyzeResponse,
    summary="Analyze Teams",
    description=(
        "Fetches GitLab activity for each member of each team and returns a ranked leaderboard. "
        "Each member gets a composite score: commits×1 + merged_MRs×5 + total_MRs×2 + closed_issues×3. "
        "Teams are sorted by their total score descending. "
        "Optionally filter activity by a date range using `since` and `until`. Mentor/admin only."
    ),
    response_description="Teams ranked by score with per-member GitLab activity stats.",
    responses={
        **_401,
        **_403,
        502: {"description": "GitLab API error while fetching member data."},
    },
)
def analyze_teams(
    body: LeaderboardAnalyzeRequest,
    db: Session = Depends(get_db),
    client=Depends(get_gitlab_client),
    current_user: User = Depends(require_mentor_or_admin),
    allowed_usernames: list[str] | None = Depends(get_allowed_gitlab_usernames),
) -> LeaderboardAnalyzeResponse:
    results = leaderboard_service.analyze_teams(
        db, client, body.teams, since=body.since, until=body.until, allowed_usernames=allowed_usernames
    )
    return LeaderboardAnalyzeResponse(teams=[TeamResult(**result) for result in results])


@router.get(
    "/batches/{batch_id}/members",
    response_model=BatchMembersResponse,
    summary="Within-Batch Member Leaderboard",
    description=(
        "Ranks all interns in a batch against each other by score, regardless of which team "
        "they're on. Mentor must be scoped to the batch (via mentor_batches), or admin. "
        "Optionally filter activity by date range using `since` and `until`."
    ),
    response_description="Individual interns in the batch, ranked by score descending.",
    responses={
        **_401,
        **_403,
        502: {"description": "GitLab API error while fetching member data."},
    },
)
def batch_member_leaderboard(
    batch_id: int,
    since: str | None = None,
    until: str | None = None,
    db: Session = Depends(get_db),
    client=Depends(get_gitlab_client),
    current_user: User = Depends(require_mentor_or_admin),
) -> BatchMembersResponse:
    if not can_access_batch(db, current_user, batch_id):
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Mentor is not scoped to this batch.")

    members = leaderboard_service.analyze_batch_members(db, client, batch_id, since=since, until=until)
    return BatchMembersResponse(batch_id=batch_id, members=members)
