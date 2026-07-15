from typing import List, Optional

from fastapi import APIRouter, Depends, Query
from sqlalchemy.orm import Session

# pyrefly: ignore [missing-import]
from app.dependencies import (
    get_allowed_gitlab_usernames,
    get_current_user,
    get_db,
    get_gitlab_client,
    require_mentor_or_admin,
)

# pyrefly: ignore [missing-import]
from app.schemas.leaderboard import (
    LeaderboardAnalyzeRequest,
    LeaderboardAnalyzeResponse,
    MemberRow,
    TeamResult,
    TeamsListResponse,
)
from internship_activity_tracker.application import leaderboard_service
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
    "/teams/{team_id}/members",
    response_model=List[MemberRow],
    summary="Get Team Member Leaderboard",
    description=(
        "Fetches GitLab activity for each current member of the given team and returns a ranked leaderboard. "
        "Members are sorted by score descending. "
        "Optionally filter activity by a date range using `since` and `until`."
    ),
    response_description="Ranked list of individual team members with GitLab activity stats.",
    responses={
        **_401,
        403: {"description": "Access denied."},
        404: {"description": "Team not found."},
        502: {"description": "GitLab API error while fetching member data."},
    },
)
def get_team_members_leaderboard(
    team_id: int,
    since: Optional[str] = Query(None, description="ISO 8601 start datetime. Filters GitLab activity from this date."),
    until: Optional[str] = Query(None, description="ISO 8601 end datetime. Filters GitLab activity up to this date."),
    db: Session = Depends(get_db),
    client=Depends(get_gitlab_client),
    current_user: User = Depends(get_current_user),
    allowed_usernames: list[str] | None = Depends(get_allowed_gitlab_usernames),
) -> List[MemberRow]:
    results = leaderboard_service.analyze_team_members(
        db, client, team_id, current_user, since=since, until=until, allowed_usernames=allowed_usernames
    )
    return [MemberRow(**result) for result in results]
