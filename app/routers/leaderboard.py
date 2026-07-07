from fastapi import APIRouter, Depends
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
    InstitutionMemberLeaderboardResponse,
    LeaderboardAnalyzeRequest,
    LeaderboardAnalyzeResponse,
    TeamResult,
    TeamsListResponse,
)
from internship_activity_tracker.application import leaderboard_service
from internship_activity_tracker.infrastructure.models import User

router = APIRouter(tags=["Leaderboard"])

_401 = {401: {"description": "Corpus login required."}}
_403 = {403: {"description": "Mentor or admin access required."}}
_403_ADMIN = {403: {"description": "Admin access required."}}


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


@router.get(
    "/institutions/{institution_id}/members",
    response_model=InstitutionMemberLeaderboardResponse,
    summary="Analyze Institution Members",
    description=(
        "Ranks individual interns sharing the same `institution_id` by GitLab activity score. "
        "This complements institution-wise aggregate analytics by comparing members within one institution. "
        "Because an institution can span multiple mentors' batch assignments, this endpoint is admin-only. "
        "Optionally filter activity by a date range using `since` and `until`."
    ),
    response_description="Institution members ranked by score.",
    responses={
        **_401,
        **_403_ADMIN,
        502: {"description": "GitLab API error while fetching member data."},
    },
)
def analyze_institution_members(
    institution_id: str,
    since: str | None = None,
    until: str | None = None,
    db: Session = Depends(get_db),
    client=Depends(get_gitlab_client),
    current_user: User = Depends(require_admin),
) -> InstitutionMemberLeaderboardResponse:
    result = leaderboard_service.analyze_institution_members(
        db,
        client,
        institution_id,
        since=since,
        until=until,
    )
    return InstitutionMemberLeaderboardResponse(**result)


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
