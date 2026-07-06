from fastapi import APIRouter, Depends, Query
from sqlalchemy.orm import Session

# pyrefly: ignore [missing-import]
from app.dependencies import get_allowed_gitlab_usernames, get_db, get_gitlab_client, require_mentor_or_admin

# pyrefly: ignore [missing-import]
from app.schemas.leaderboard import (
    LeaderboardAnalyzeRequest,
    LeaderboardAnalyzeResponse,
    MemberLeaderboardResponse,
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
    "/members/teams/{team_id}",
    response_model=MemberLeaderboardResponse,
    summary="Analyze Team Member Leaderboard",
    description=(
        "Fetches GitLab activity for current members of one team and returns individuals ranked by score. "
        "The score reuses the existing formula: commits×1 + merged_MRs×5 + total_MRs×2 + closed_issues×3. "
        "Optionally filter activity by a date range using `since` and `until`. Mentor/admin only."
    ),
    response_description="Individual members ranked within the selected team.",
    responses={**_401, **_403},
)
def analyze_team_members(
    team_id: int,
    since: str | None = Query(default=None, description="ISO 8601 start datetime."),
    until: str | None = Query(default=None, description="ISO 8601 end datetime."),
    db: Session = Depends(get_db),
    client=Depends(get_gitlab_client),
    current_user: User = Depends(require_mentor_or_admin),
    allowed_usernames: list[str] | None = Depends(get_allowed_gitlab_usernames),
) -> MemberLeaderboardResponse:
    result = leaderboard_service.analyze_team_members(
        db,
        client,
        current_user,
        team_id,
        since=since,
        until=until,
        allowed_usernames=allowed_usernames,
    )
    return MemberLeaderboardResponse(**result)


@router.get(
    "/members/batches/{batch_id}",
    response_model=MemberLeaderboardResponse,
    summary="Analyze Batch Member Leaderboard",
    description=(
        "Fetches GitLab activity for interns in one batch and returns individuals ranked by score. "
        "The score reuses the existing formula: commits×1 + merged_MRs×5 + total_MRs×2 + closed_issues×3. "
        "Optionally filter activity by a date range using `since` and `until`. Mentor/admin only."
    ),
    response_description="Individual members ranked within the selected batch.",
    responses={**_401, **_403},
)
def analyze_batch_members(
    batch_id: int,
    since: str | None = Query(default=None, description="ISO 8601 start datetime."),
    until: str | None = Query(default=None, description="ISO 8601 end datetime."),
    db: Session = Depends(get_db),
    client=Depends(get_gitlab_client),
    current_user: User = Depends(require_mentor_or_admin),
    allowed_usernames: list[str] | None = Depends(get_allowed_gitlab_usernames),
) -> MemberLeaderboardResponse:
    result = leaderboard_service.analyze_batch_members(
        db,
        client,
        current_user,
        batch_id,
        since=since,
        until=until,
        allowed_usernames=allowed_usernames,
    )
    return MemberLeaderboardResponse(**result)


@router.get(
    "/members/colleges/{institution_id}",
    response_model=MemberLeaderboardResponse,
    summary="Analyze College Member Leaderboard",
    description=(
        "Fetches GitLab activity for interns in one institution and returns individuals ranked by score. "
        "The score reuses the existing formula: commits×1 + merged_MRs×5 + total_MRs×2 + closed_issues×3. "
        "Mentors only see interns from their assigned batches. "
        "Optionally filter activity by a date range using `since` and `until`. Mentor/admin only."
    ),
    response_description="Individual members ranked within the selected college/institution.",
    responses={**_401, **_403},
)
def analyze_college_members(
    institution_id: str,
    since: str | None = Query(default=None, description="ISO 8601 start datetime."),
    until: str | None = Query(default=None, description="ISO 8601 end datetime."),
    db: Session = Depends(get_db),
    client=Depends(get_gitlab_client),
    current_user: User = Depends(require_mentor_or_admin),
    allowed_usernames: list[str] | None = Depends(get_allowed_gitlab_usernames),
) -> MemberLeaderboardResponse:
    result = leaderboard_service.analyze_college_members(
        db,
        client,
        current_user,
        institution_id,
        since=since,
        until=until,
        allowed_usernames=allowed_usernames,
    )
    return MemberLeaderboardResponse(**result)
