from fastapi import APIRouter, Depends, Query, Request
from sqlalchemy.orm import Session

# pyrefly: ignore [missing-import]
from app.dependencies import get_corpus_token, get_current_user, get_db

# pyrefly: ignore [missing-import]
from app.schemas.standup import StandupResponse, StandupStreaksResponse

# pyrefly: ignore [missing-import]
from app.session_store import get_session
from internship_activity_tracker.application import standup_service
from internship_activity_tracker.infrastructure.models import User

router = APIRouter(tags=["Standup"])

_401 = {401: {"description": "Corpus login required."}}


@router.get(
    "",
    response_model=StandupResponse,
    summary="Standup Overview",
    description=(
        "Returns the current user's standup scope, accessible batches, and visible interns. "
        "Interns see only themselves. Mentors see interns from their assigned batches. "
        "Admins can work across all batches."
    ),
    response_description="Standup workspace scope with batch options and visible interns.",
    # pyrefly: ignore [bad-argument-type]
    responses=_401,
)
def get_standup_overview(db: Session = Depends(get_db), current_user: User = Depends(get_current_user)):
    return StandupResponse(data=standup_service.standup_overview(db, current_user))


@router.get(
    "/status/daily",
    summary="Daily Standup Status",
    description=(
        "Returns who submitted and who missed their standup for a specific date. "
        "Provide `date` in YYYY-MM-DD format. "
        "Results are cached in the session — call `/standup/refresh` to force a fresh fetch."
    ),
    response_description="Per-member standup submission status for the given date.",
    # pyrefly: ignore [bad-argument-type]
    responses=_401,
)
def get_standup_daily_status(
    request: Request,
    date: str = Query(
        ...,
        description="Date to check standup status for (YYYY-MM-DD).",
        # pyrefly: ignore [bad-argument-type]
        examples={"default": {"summary": "Example", "value": "2025-06-14"}},
    ),
    batch_id: int | None = Query(
        default=None,
        description="Optional batch filter. Ignored for interns.",
    ),
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
    corpus_token: str = Depends(get_corpus_token),
):
    browser_session = get_session(request)
    return standup_service.get_daily_team_status(
        db,
        current_user,
        corpus_token,
        date,
        batch_id=batch_id,
        snapshot=browser_session.standup_snapshot if browser_session else None,
        snapshot_lock=browser_session.standup_snapshot_lock if browser_session else None,
    )


@router.get(
    "/status/weekly",
    summary="Weekly Standup Status",
    description=(
        "Returns standup submission status for every day of the week that contains the given date. "
        "Provide any date within the target week in YYYY-MM-DD format. "
        "Results are cached in the session — call `/standup/refresh` to force a fresh fetch."
    ),
    response_description="Per-day, per-member standup status for the target week.",
    # pyrefly: ignore [bad-argument-type]
    responses=_401,
)
def get_standup_weekly_status(
    request: Request,
    date: str = Query(
        ...,
        description="Any date within the target week (YYYY-MM-DD).",
        # pyrefly: ignore [bad-argument-type]
        examples={"default": {"summary": "Example", "value": "2025-06-14"}},
    ),
    batch_id: int | None = Query(
        default=None,
        description="Optional batch filter. Ignored for interns.",
    ),
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
    corpus_token: str = Depends(get_corpus_token),
):
    browser_session = get_session(request)
    return standup_service.get_weekly_team_status(
        db,
        current_user,
        corpus_token,
        date,
        batch_id=batch_id,
        snapshot=browser_session.standup_snapshot if browser_session else None,
        snapshot_lock=browser_session.standup_snapshot_lock if browser_session else None,
    )


@router.get(
    "/analytics",
    summary="Standup Analytics",
    description=(
        "Returns standup analytics — attendance rates and submission patterns — "
        "for a date range. Both `start` and `end` are required in YYYY-MM-DD format."
    ),
    response_description="Standup analytics over the requested date range.",
    # pyrefly: ignore [bad-argument-type]
    responses=_401,
)
def get_standup_analytics(
    request: Request,
    start: str = Query(
        ...,
        description="Start of the date range (YYYY-MM-DD).",
        # pyrefly: ignore [bad-argument-type]
        examples={"default": {"summary": "Example", "value": "2025-06-01"}},
    ),
    end: str = Query(
        ...,
        description="End of the date range (YYYY-MM-DD).",
        # pyrefly: ignore [bad-argument-type]
        examples={"default": {"summary": "Example", "value": "2025-06-14"}},
    ),
    batch_id: int | None = Query(
        default=None,
        description="Optional batch filter. Ignored for interns.",
    ),
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
    corpus_token: str = Depends(get_corpus_token),
):
    browser_session = get_session(request)
    return standup_service.get_standup_analytics(
        db,
        current_user,
        corpus_token,
        start,
        end,
        batch_id=batch_id,
        snapshot=browser_session.standup_snapshot if browser_session else None,
        snapshot_lock=browser_session.standup_snapshot_lock if browser_session else None,
    )


@router.post(
    "/refresh",
    summary="Refresh Standup Cache",
    description=(
        "Clears the standup data cached in the current session. "
        "The next call to any standup endpoint will fetch fresh data from Corpus. "
        "Use this if standup statuses seem stale."
    ),
    response_description="Status ok and whether the cache was actually cleared.",
    # pyrefly: ignore [bad-argument-type]
    responses=_401,
)
def refresh_standup_snapshot(request: Request, current_user: User = Depends(get_current_user)):
    _ = current_user
    browser_session = get_session(request)
    if browser_session is None:
        return {"status": "ok", "invalidated": False}
    with browser_session.standup_snapshot_lock:
        browser_session.standup_snapshot.clear()
    return {"status": "ok", "invalidated": True}


@router.get(
    "/streaks",
    response_model=StandupStreaksResponse,
    summary="Standup Miss Streaks",
    description=(
        "Returns miss streak statistics for each intern in the selected batch. "
        "The streak is computed over the batch period (start_date to today). "
        "Interns whose current consecutive miss streak meets or exceeds the "
        "configurable threshold are flagged as at-risk."
    ),
    response_description="Per-intern streak stats and at-risk list sorted by streak length.",
    # pyrefly: ignore [bad-argument-type]
    responses=_401,
)
def get_standup_streaks(
    request: Request,
    batch_id: int | None = Query(
        default=None,
        description="Optional batch filter. Ignored for interns.",
    ),
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
    corpus_token: str = Depends(get_corpus_token),
):
    browser_session = get_session(request)
    return standup_service.get_standup_streaks(
        db,
        current_user,
        corpus_token,
        batch_id=batch_id,
        snapshot=browser_session.standup_snapshot if browser_session else None,
        snapshot_lock=browser_session.standup_snapshot_lock if browser_session else None,
    )


@router.get(
    "/at-risk",
    summary="At-Risk Interns",
    description=(
        "Returns only interns whose current miss streak meets or exceeds the "
        "configurable threshold. Sorted by streak length descending (most "
        "consecutive misses first). Useful for mentor dashboard widgets."
    ),
    response_description="At-risk interns with streak details.",
    # pyrefly: ignore [bad-argument-type]
    responses=_401,
)
def get_at_risk_interns(
    request: Request,
    batch_id: int | None = Query(
        default=None,
        description="Optional batch filter. Ignored for interns.",
    ),
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
    corpus_token: str = Depends(get_corpus_token),
):
    browser_session = get_session(request)
    full = standup_service.get_standup_streaks(
        db,
        current_user,
        corpus_token,
        batch_id=batch_id,
        snapshot=browser_session.standup_snapshot if browser_session else None,
        snapshot_lock=browser_session.standup_snapshot_lock if browser_session else None,
    )
    return {
        "threshold": full["threshold"],
        "at_risk_interns": full["at_risk_interns"],
        "at_risk_count": full["at_risk_count"],
        "range_start": full["range_start"],
        "range_end": full["range_end"],
        "batch_id": full["batch_id"],
        "batch_name": full["batch_name"],
    }


@router.get(
    "/users/search",
    summary="Search Standup Users",
    description=(
        "Search for users by name or username within the current user's scope. "
        "Used by the frontend to populate standup lookup dropdowns. "
        "`query` can be empty to return all visible users."
    ),
    response_description="Matching users with standup-relevant fields.",
    # pyrefly: ignore [bad-argument-type]
    responses=_401,
)
def search_standup_users(
    query: str = Query(
        default="",
        min_length=0,
        description="Search term (name or username). Can be empty.",
        # pyrefly: ignore [bad-argument-type]
        examples={"default": {"summary": "Example", "value": "alice"}},
    ),
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    return standup_service.search_standup_users(db, current_user, query)


@router.get(
    "/verify/interns/{corpus_username}",
    summary="Verify Intern Standup",
    description=(
        "Check whether a specific intern submitted their standup on a given date. "
        "Provide the intern's Corpus username in the path and the date as a query parameter."
    ),
    response_description="Submission status and audio details for the intern on that date.",
    responses={**_401, 404: {"description": "Intern not found."}},
)
def verify_standup_intern(
    corpus_username: str,
    request: Request,
    date: str = Query(
        ...,
        description="Date to verify (YYYY-MM-DD).",
        # pyrefly: ignore [bad-argument-type]
        examples={"default": {"summary": "Example", "value": "2025-06-14"}},
    ),
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
    corpus_token: str = Depends(get_corpus_token),
):
    browser_session = get_session(request)
    return standup_service.verify_user_standup(
        db,
        current_user,
        corpus_token,
        corpus_username,
        date,
        snapshot=browser_session.standup_snapshot if browser_session else None,
        snapshot_lock=browser_session.standup_snapshot_lock if browser_session else None,
    )


@router.get(
    "/users/{corpus_username}/audios",
    summary="Get Standup Audio Recordings",
    description=(
        "Returns the standup audio recordings submitted by a user. "
        "Each item includes the audio URL, submission date, and time slot (morning/afternoon)."
    ),
    response_description="List of standup audio records.",
    responses={**_401, 404: {"description": "User not found."}},
)
def get_standup_user_audios(
    corpus_username: str,
    request: Request,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
    corpus_token: str = Depends(get_corpus_token),
):
    browser_session = get_session(request)
    return standup_service.get_user_audios(
        db,
        current_user,
        corpus_token,
        corpus_username,
        snapshot=browser_session.standup_snapshot if browser_session else None,
        snapshot_lock=browser_session.standup_snapshot_lock if browser_session else None,
    )


@router.get(
    "/records/{record_id}/url",
    summary="Get Standup Record URL",
    description="Returns a playable URL for a specific standup audio record by its ID.",
    response_description="Playable audio URL.",
    # pyrefly: ignore [bad-argument-type]
    responses=_401,
)
def get_standup_record_url(
    record_id: str,
    corpus_token: str = Depends(get_corpus_token),
    current_user: User = Depends(get_current_user),
):
    _ = current_user
    return standup_service.get_record_url(corpus_token, record_id)


@router.get(
    "/taggable-interns/search",
    summary="Search Taggable Interns",
    description=(
        "Search all interns across batches for standup tagging. "
        "Returns a compact payload for the upload-form dropdown. "
        "Unlike the general user search, this endpoint is intentionally "
        "cross-batch — no mentor scoping is applied."
    ),
    response_description="List of matching interns with id, name, corpus_username.",
    # pyrefly: ignore [bad-argument-type]
    responses=_401,
)
def search_taggable_interns(
    query: str = Query(
        default="",
        min_length=0,
        description="Search term (matches name, corpus_username, email).",
        # pyrefly: ignore [bad-argument-type]
        examples={"default": {"summary": "Example", "value": "alice"}},
    ),
    limit: int = Query(
        default=20,
        ge=1,
        le=100,
        description="Maximum number of results.",
        # pyrefly: ignore [bad-argument-type]
    ),
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    _ = current_user
    return standup_service.search_taggable_interns(db, query, limit=limit)
