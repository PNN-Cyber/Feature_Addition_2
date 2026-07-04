from fastapi import APIRouter, Depends, Query, Request
from sqlalchemy import select
from sqlalchemy.orm import Session

# pyrefly: ignore [missing-import]
from app.dependencies import get_allowed_gitlab_usernames, get_db, get_gitlab_client, require_mentor_or_admin

# pyrefly: ignore [missing-import]
from app.schemas.timelog_analytics import (
    BatchTimelogAnalyticsRequest,
    BatchTimelogAnalyticsResponse,
    InternTimelogAnalyticsResponse,
)

# pyrefly: ignore [missing-import]
from app.session_store import get_session
from internship_activity_tracker.application import timelog_analytics_service
from internship_activity_tracker.infrastructure.models import Batch, User

router = APIRouter(tags=["Timelog Analytics"])

_401 = {401: {"description": "Corpus or GitLab login required."}}
_403 = {403: {"description": "Mentor or admin access required."}}
_since_q = Query(
    ...,
    description="Start of the date range (YYYY-MM-DD).",
    # pyrefly: ignore [bad-argument-type]
    examples={"default": {"summary": "Example", "value": "2025-06-01"}},
)
_until_q = Query(
    ...,
    description="End of the date range (YYYY-MM-DD).",
    # pyrefly: ignore [bad-argument-type]
    examples={"default": {"summary": "Example", "value": "2025-06-07"}},
)


@router.get(
    "/users/{username}",
    response_model=InternTimelogAnalyticsResponse,
    summary="Get Intern Time-Log Analytics",
    description=(
        "Returns a standalone time-log analytics view for one intern: total hours, "
        "a zero-filled daily breakdown, a breakdown by issue vs. MR, and a per-project breakdown. "
        "Data is fetched via the existing time-log pipeline — no duplicate fetching logic. "
        "If the intern belongs to a batch with an expected weekly hours target, the target "
        "is pro-rated to the selected date range and `below_target` is set accordingly."
    ),
    response_description="Time-log analytics for one intern.",
    # pyrefly: ignore [bad-argument-type]
    responses=_401,
)
def get_intern_timelog_analytics(
    username: str,
    request: Request,
    since: str = _since_q,
    until: str = _until_q,
    db: Session = Depends(get_db),
    client=Depends(get_gitlab_client),
) -> InternTimelogAnalyticsResponse:
    row = db.scalar(select(User).where(User.gitlab_username == username))
    expected_weekly_hours = row.batch.expected_weekly_hours if row and row.batch else None
    return InternTimelogAnalyticsResponse(
        **timelog_analytics_service.get_intern_timelog_analytics(
            client,
            username,
            since=since,
            until=until,
            name=(row.name if row else username),
            expected_weekly_hours=expected_weekly_hours,
            browser_session=get_session(request),
        )
    )


@router.post(
    "/batch",
    response_model=BatchTimelogAnalyticsResponse,
    summary="Batch Time-Log Analytics",
    description=(
        "Returns time-log analytics for a batch of interns, computed concurrently. "
        "Includes a batch-level summary: total/average hours and how many interns are below the "
        "batch's expected weekly hours target (pass `batch_id` to source the target). Mentor/admin only."
    ),
    response_description="Per-intern time-log analytics plus a batch summary.",
    responses={**_401, **_403},
)
def get_batch_timelog_analytics(
    body: BatchTimelogAnalyticsRequest,
    db: Session = Depends(get_db),
    client=Depends(get_gitlab_client),
    _current_user=Depends(require_mentor_or_admin),
    allowed_usernames: list[str] | None = Depends(get_allowed_gitlab_usernames),
) -> BatchTimelogAnalyticsResponse:
    expected_weekly_hours = None
    if body.batch_id is not None:
        batch = db.get(Batch, body.batch_id)
        expected_weekly_hours = batch.expected_weekly_hours if batch else None
    return BatchTimelogAnalyticsResponse(
        **timelog_analytics_service.get_batch_timelog_analytics(
            client,
            body.interns,
            since=body.since,
            until=body.until,
            expected_weekly_hours=expected_weekly_hours,
            allowed_usernames=allowed_usernames,
        )
    )
