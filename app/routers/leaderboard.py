from fastapi import APIRouter, Depends, Query
from sqlalchemy.orm import Session

# pyrefly: ignore [missing-import]
from app.dependencies import (
    get_allowed_gitlab_usernames,
    get_db,
    get_gitlab_client,
    require_admin,
    require_mentor_or_admin,
)

# pyrefly: ignore [missing-import]
from app.schemas.leaderboard import (
    InstitutionLeaderboardResponse,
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
    "/institutions/{institution_id}/members",
    response_model=InstitutionLeaderboardResponse,
    summary="Get Institution Member Leaderboard",
    description=(
        "Returns a ranked list of individual interns belonging to the same institution "
        "sorted by score descending. Admin only."
    ),
    response_description="Ranked list of individual interns with GitLab activity stats.",
    responses={
        **_401,
        403: {"description": "Admin access required."},
        502: {"description": "GitLab API error while fetching member data."},
    },
)
def get_institution_leaderboard(
    institution_id: str,
    since: str | None = Query(default=None, description="ISO 8601 start datetime."),
    until: str | None = Query(default=None, description="ISO 8601 end datetime."),
    db: Session = Depends(get_db),
    client=Depends(get_gitlab_client),
    current_user: User = Depends(require_admin),
) -> InstitutionLeaderboardResponse:
    results = leaderboard_service.analyze_institution_members(db, client, institution_id, since=since, until=until)
    return InstitutionLeaderboardResponse(members=[MemberRow(**result) for result in results])
