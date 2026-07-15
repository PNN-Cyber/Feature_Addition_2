from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

# pyrefly: ignore [missing-import]
from app.dependencies import (
    get_allowed_gitlab_usernames,
    get_corpus_token,
    get_current_user,
    get_db,
    get_gitlab_client,
    get_optional_corpus_token,
    get_optional_ehrs_token,
    require_mentor_or_admin,
)

# pyrefly: ignore [missing-import]
from app.schemas.weekly_performance import BatchWeeklyRequest, WeeklyActivityResponse, WeeklyPerformanceRequest
from internship_activity_tracker.application import weekly_performance_service
from internship_activity_tracker.infrastructure.models import User

router = APIRouter(tags=["Weekly Performance"])

_401 = {401: {"description": "Corpus or GitLab login required."}}
_403 = {403: {"description": "Mentor or admin access required."}}


@router.post(
    "/single",
    response_model=WeeklyActivityResponse,
    summary="My Weekly Activity",
    description=(
        "Generates a GitLab activity report for the currently logged-in intern for a given date range. "
        "Returns daily breakdowns of commits, MRs, issues, and time logged on GitLab, "
        "plus standup audio submissions from Corpus. "
        "`start_date` and `end_date` are optional — defaults to the last 7 days. "
        "Set `include_commits=true` to also receive the full commit list (slower)."
    ),
    response_description="Weekly activity broken down by day, with totals.",
    # pyrefly: ignore [bad-argument-type]
    responses=_401,
)
def get_single_intern_weekly(
    body: WeeklyPerformanceRequest,
    current_user: User = Depends(get_current_user),
    corpus_token: str = Depends(get_corpus_token),
    ehrs_token: str | None = Depends(get_optional_ehrs_token),
    client=Depends(get_gitlab_client),
) -> WeeklyActivityResponse:
    return weekly_performance_service.get_single_weekly_activity(
        current_user,
        client,
        corpus_token,
        ehrs_token=ehrs_token,
        start_date=body.start_date,
        end_date=body.end_date,
        include_commits=body.include_commits,
    )


@router.post(
    "/batch",
    response_model=list[WeeklyActivityResponse],
    summary="Batch Weekly Activity",
    description=(
        "Generates weekly GitLab activity reports for a list of interns in parallel. "
        "Intended for mentors and admins to review their batch's activity for a given week. "
        "`start_date` and `end_date` are required. "
        "Each intern entry needs at least a `gitlab_username`. "
        "Set `include_commits=true` to include full commit lists (significantly slower for large batches)."
    ),
    response_description="List of weekly activity reports — one per intern.",
    responses={**_401, **_403},
)
def get_batch_weekly(
    body: BatchWeeklyRequest,
    db: Session = Depends(get_db),
    client=Depends(get_gitlab_client),
    current_user: User = Depends(require_mentor_or_admin),
    allowed_usernames: list[str] | None = Depends(get_allowed_gitlab_usernames),
    corpus_token: str | None = Depends(get_optional_corpus_token),
    ehrs_token: str | None = Depends(get_optional_ehrs_token),
) -> list[WeeklyActivityResponse]:
    return weekly_performance_service.get_batch_weekly_activity(
        db,
        current_user,
        client,
        body.interns,
        start_date=body.start_date,
        end_date=body.end_date,
        allowed_usernames=allowed_usernames,
        corpus_token=corpus_token,
        ehrs_token=ehrs_token,
        include_commits=body.include_commits,
    )
