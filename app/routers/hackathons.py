from fastapi import APIRouter, Depends, Query
from sqlalchemy.orm import Session

# pyrefly: ignore [missing-import]
from app.dependencies import get_current_user, get_db, get_gitlab_client

# pyrefly: ignore [missing-import]
from app.schemas.hackathon import (
    HackathonContributionsResponse,
    HackathonLeaderboardResponse,
    HackathonListResponse,
    HackathonLocationPayload,
    HackathonLocationRecord,
    HackathonPayload,
    HackathonPhasePayload,
    HackathonPhaseRecord,
    HackathonPhaseUpdatePayload,
    HackathonProjectPayload,
    HackathonProjectRecord,
    HackathonRecord,
    HackathonRegistrationPayload,
    HackathonRegistrationRecord,
    HackathonScorePayload,
    HackathonSeriesPayload,
    HackathonSeriesRecord,
    HackathonSubmissionPayload,
    HackathonSubmissionRecord,
    HackathonUpdatePayload,
)
from internship_activity_tracker.application import (
    hackathon_contribution_service,
    hackathon_location_service,
    hackathon_project_service,
    hackathon_series_service,
    hackathon_service,
)
from internship_activity_tracker.infrastructure.gitlab.client import GitLabClient
from internship_activity_tracker.infrastructure.models import User

router = APIRouter(tags=["Hackathons"])

_401 = {401: {"description": "Login required."}}
_403 = {403: {"description": "Admin access required."}}
_404 = {404: {"description": "Hackathon not found."}}
_409 = {409: {"description": "Validation failed."}}


@router.get(
    "",
    response_model=HackathonListResponse,
    summary="List Hackathons",
    description=(
        "List hackathons. Filterable by status (active/upcoming/past/completed/draft/cancelled), "
        "batch_id. Paginated with 20 per page."
    ),
)
def list_hackathons(
    status: str | None = Query(default=None, description="Filter: active/upcoming/past/completed/draft/cancelled."),
    batch_id: int | None = Query(default=None, description="Scope to a batch."),
    page: int = Query(default=1, ge=1, description="Page number."),
    per_page: int = Query(default=20, ge=1, le=100, description="Items per page."),
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    return hackathon_service.list_hackathons(
        db,
        current_user,
        status=status,
        batch_id=batch_id,
        page=page,
        per_page=per_page,
    )


@router.get(
    "/{hackathon_id}",
    response_model=HackathonRecord,
    summary="Get Hackathon",
    description=(
        "Get full hackathon detail including phases with remaining time and submission status, "
        "participant count, and the current user's registration status."
    ),
    responses={**_404},
)
def get_hackathon(
    hackathon_id: int,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    return hackathon_service.get_hackathon(db, current_user, hackathon_id)


@router.post(
    "",
    response_model=HackathonRecord,
    status_code=201,
    summary="Create Hackathon",
    description="Admin-only. Create a hackathon. It starts in `draft` status; end_date must be after start_date.",
    responses={**_401, **_403, **_409},
)
def create_hackathon(
    payload: HackathonPayload,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    result = hackathon_service.create_hackathon(
        db,
        current_user,
        name=payload.name,
        description=payload.description,
        batch_id=payload.batch_id,
        start_date=payload.start_date,
        end_date=payload.end_date,
        max_team_size=payload.max_team_size,
    )
    return HackathonRecord(**result)


@router.patch(
    "/{hackathon_id}",
    response_model=HackathonRecord,
    summary="Update Hackathon",
    description=(
        "Admin-only. Update hackathon details. Only the supplied fields change. "
        "The window cannot be narrowed past an existing phase's submission_deadline. "
        "Status transitions follow: draft→active|cancelled, active→completed|cancelled."
    ),
    responses={**_401, **_403, **_404, **_409},
)
def update_hackathon(
    hackathon_id: int,
    payload: HackathonUpdatePayload,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    result = hackathon_service.update_hackathon(
        db,
        current_user,
        hackathon_id=hackathon_id,
        name=payload.name,
        description=payload.description,
        batch_id=payload.batch_id,
        start_date=payload.start_date,
        end_date=payload.end_date,
        max_team_size=payload.max_team_size,
        status=payload.status,
    )
    return HackathonRecord(**result)


@router.delete(
    "/{hackathon_id}",
    response_model=HackathonRecord,
    summary="Cancel Hackathon",
    description=(
        "Admin-only. Soft-delete: sets `status` to `cancelled` and returns the updated hackathon. "
        "The row and its phases, registrations, and submissions are retained."
    ),
    responses={**_401, **_403, **_404},
)
def cancel_hackathon(
    hackathon_id: int,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    result = hackathon_service.cancel_hackathon(db, current_user, hackathon_id)
    return HackathonRecord(**result)


# ── phases ──


@router.post(
    "/{hackathon_id}/phases",
    response_model=HackathonPhaseRecord,
    status_code=201,
    summary="Add Phase",
    description="Admin-only. Add a phase to a hackathon. The submission_deadline must fall within the hackathon window.",
    responses={**_401, **_403, **_404, **_409},
)
def add_phase(
    hackathon_id: int,
    payload: HackathonPhasePayload,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    result = hackathon_service.add_phase(
        db,
        current_user,
        hackathon_id=hackathon_id,
        name=payload.name,
        description=payload.description,
        order=payload.order,
        submission_deadline=payload.submission_deadline,
        max_score=payload.max_score,
    )
    return HackathonPhaseRecord(**result)


@router.patch(
    "/{hackathon_id}/phases/{phase_id}",
    response_model=HackathonPhaseRecord,
    summary="Update Phase",
    description="Admin-only. Update a phase. A new submission_deadline must stay within the hackathon window.",
    responses={**_401, **_403, 404: {"description": "Hackathon or phase not found."}, **_409},
)
def update_phase(
    hackathon_id: int,
    phase_id: int,
    payload: HackathonPhaseUpdatePayload,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    result = hackathon_service.update_phase(
        db,
        current_user,
        hackathon_id=hackathon_id,
        phase_id=phase_id,
        name=payload.name,
        description=payload.description,
        order=payload.order,
        submission_deadline=payload.submission_deadline,
        max_score=payload.max_score,
    )
    return HackathonPhaseRecord(**result)


@router.delete(
    "/{hackathon_id}/phases/{phase_id}",
    status_code=204,
    summary="Delete Phase",
    description="Admin-only. Permanently remove a phase and its submissions.",
    responses={**_401, **_403, 404: {"description": "Hackathon or phase not found."}},
)
def delete_phase(
    hackathon_id: int,
    phase_id: int,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    hackathon_service.delete_phase(db, current_user, hackathon_id, phase_id)


# ── registrations ──


@router.post(
    "/{hackathon_id}/register",
    response_model=HackathonRegistrationRecord,
    status_code=201,
    summary="Register for Hackathon",
    description=(
        "Intern-only. Register the current user for a hackathon. "
        "The hackathon must be in draft status and not yet started. "
        "Optionally join with a team."
    ),
    responses={**_401, 403: {"description": "Intern access required."}, **_404, **_409},
)
def register_for_hackathon(
    hackathon_id: int,
    payload: HackathonRegistrationPayload = HackathonRegistrationPayload(),
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    result = hackathon_service.register_for_hackathon(
        db,
        current_user,
        hackathon_id,
        team_id=payload.team_id,
    )
    return HackathonRegistrationRecord(**result)


@router.delete(
    "/{hackathon_id}/register",
    status_code=204,
    summary="Unregister from Hackathon",
    description="Intern-only. Remove the current user's registration from a hackathon.",
    responses={**_401, 403: {"description": "Intern access required."}, **_404, **_409},
)
def unregister_from_hackathon(
    hackathon_id: int,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    hackathon_service.unregister_from_hackathon(db, current_user, hackathon_id)


# ── submissions ──


_400 = {400: {"description": "Bad request — e.g. deadline passed."}}


@router.post(
    "/{hackathon_id}/phases/{phase_id}/submissions",
    response_model=HackathonSubmissionRecord,
    status_code=201,
    summary="Submit Work",
    description=(
        "Intern-only. Submit work for a phase. You must be registered for the hackathon, "
        "the hackathon must be active, and the phase deadline must not have passed."
    ),
    responses={**_401, 403: {"description": "Intern access required."}, **_404, **_409, **_400},
)
def submit_work(
    hackathon_id: int,
    phase_id: int,
    payload: HackathonSubmissionPayload,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    result = hackathon_service.submit_work(
        db,
        current_user,
        hackathon_id=hackathon_id,
        phase_id=phase_id,
        file_urls=payload.file_urls,
        notes=payload.notes,
    )
    return HackathonSubmissionRecord(**result)


@router.get(
    "/{hackathon_id}/phases/{phase_id}/submissions",
    response_model=list[HackathonSubmissionRecord],
    summary="List Submissions",
    description=("List submissions for a phase. Admins and mentors see all submissions; interns see only their own."),
    responses={**_401, **_404},
)
def list_submissions(
    hackathon_id: int,
    phase_id: int,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    result = hackathon_service.list_submissions(db, current_user, hackathon_id, phase_id)
    return [HackathonSubmissionRecord(**s) for s in result]


@router.get(
    "/{hackathon_id}/my-submissions",
    response_model=list[HackathonSubmissionRecord],
    summary="My Submissions",
    description="Intern-only. List the current user's own submissions across all phases of a hackathon.",
    responses={**_401, 403: {"description": "Intern access required."}, **_404},
)
def list_my_submissions(
    hackathon_id: int,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    result = hackathon_service.list_my_submissions(db, current_user, hackathon_id)
    return [HackathonSubmissionRecord(**s) for s in result]


@router.patch(
    "/{hackathon_id}/phases/{phase_id}/submissions/{submission_id}/score",
    response_model=HackathonSubmissionRecord,
    summary="Score Submission",
    description="Admin or mentor-only. Score a submission. The score cannot exceed the phase max_score.",
    responses={**_401, 403: {"description": "Admin or mentor access required."}, **_404, **_409},
)
def score_submission(
    hackathon_id: int,
    phase_id: int,
    submission_id: int,
    payload: HackathonScorePayload,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    result = hackathon_service.score_submission(
        db,
        current_user,
        hackathon_id=hackathon_id,
        phase_id=phase_id,
        submission_id=submission_id,
        score=payload.score,
        notes=payload.notes,
    )
    return HackathonSubmissionRecord(**result)


# ── leaderboard ──


@router.get(
    "/{hackathon_id}/leaderboard",
    response_model=HackathonLeaderboardResponse,
    summary="Get Leaderboard",
    description="Get the ranked leaderboard for a hackathon, ordered by total score descending.",
    responses={**_404},
)
def get_leaderboard(
    hackathon_id: int,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    return hackathon_service.get_leaderboard(db, current_user, hackathon_id)


# ── locations ──


@router.put(
    "/{hackathon_id}/location",
    response_model=HackathonLocationRecord,
    summary="Upsert Location",
    description="Admin-only. Create or update the physical location for a hackathon.",
    responses={**_401, **_403, **_404, **_409},
)
def upsert_location(
    hackathon_id: int,
    payload: HackathonLocationPayload,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    result = hackathon_location_service.upsert_location(
        db,
        current_user,
        hackathon_id=hackathon_id,
        venue_name=payload.venue_name,
        longitude=payload.longitude,
        latitude=payload.latitude,
        address=payload.address,
    )
    return HackathonLocationRecord(**result)


@router.get(
    "/{hackathon_id}/location",
    response_model=HackathonLocationRecord,
    summary="Get Location",
    description="Get the physical location for a hackathon.",
    responses={**_401, **_404},
)
def get_location(
    hackathon_id: int,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    result = hackathon_location_service.get_location(db, current_user, hackathon_id)
    return HackathonLocationRecord(**result)


@router.delete(
    "/{hackathon_id}/location",
    status_code=204,
    summary="Delete Location",
    description="Admin-only. Remove the physical location from a hackathon.",
    responses={**_401, **_403, **_404},
)
def delete_location(
    hackathon_id: int,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    hackathon_location_service.delete_location(db, current_user, hackathon_id)


# ── series ──


@router.post(
    "/series",
    response_model=HackathonSeriesRecord,
    status_code=201,
    summary="Create Series",
    description="Admin-only. Create a recurring hackathon series (daily/weekly/monthly/custom).",
    responses={**_401, **_403, **_409},
)
def create_series(
    payload: HackathonSeriesPayload,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    result = hackathon_series_service.create_series(
        db,
        current_user,
        name=payload.name,
        description=payload.description,
        batch_id=payload.batch_id,
        frequency=payload.frequency,
        interval=payload.interval,
        custom_dates=payload.custom_dates,
        start_date=payload.start_date,
        end_date=payload.end_date,
        duration_hours=payload.duration_hours,
        max_team_size=payload.max_team_size,
    )
    return HackathonSeriesRecord(**result)


@router.get(
    "/series",
    response_model=list[HackathonSeriesRecord],
    summary="List Series",
    description="Admin-only. List all hackathon series.",
    responses={**_401, **_403},
)
def list_series(
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    result = hackathon_series_service.list_series(db, current_user)
    return [HackathonSeriesRecord(**r) for r in result]


@router.get(
    "/series/{series_id}",
    response_model=HackathonSeriesRecord,
    summary="Get Series",
    description="Admin-only. Get a series with its generated hackathons.",
    responses={**_401, **_403, **_404},
)
def get_series(
    series_id: int,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    result = hackathon_series_service.get_series(db, current_user, series_id)
    return HackathonSeriesRecord(**result)


@router.post(
    "/series/{series_id}/generate",
    response_model=HackathonSeriesRecord,
    summary="Generate Instances",
    description="Admin-only. Generate or regenerate individual hackathons from a series. Skips existing dates.",
    responses={**_401, **_403, **_404, **_409},
)
def generate_instances(
    series_id: int,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    result = hackathon_series_service.generate_instances(db, current_user, series_id)
    return HackathonSeriesRecord(**result)


# ── project links ──


@router.put(
    "/{hackathon_id}/projects",
    response_model=HackathonProjectRecord,
    summary="Link Project",
    description=(
        "Link a GitLab project to the hackathon. Team members must be active project members. "
        "Interns link to their own submission; mentors/admins can specify submission_id."
    ),
    responses={**_401, 403: {"description": "Intern, mentor, or admin access required."}, **_404, **_409},
)
def link_project(
    hackathon_id: int,
    payload: HackathonProjectPayload,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
    gl_client: GitLabClient = Depends(get_gitlab_client),
):
    result = hackathon_project_service.link_project(
        db,
        gl_client,
        current_user,
        hackathon_id=hackathon_id,
        project_path=payload.project_path,
        team_members=payload.team_members,
        submission_id=payload.submission_id,
    )
    return HackathonProjectRecord(**result)


@router.get(
    "/{hackathon_id}/projects",
    response_model=list[HackathonProjectRecord],
    summary="List Linked Projects",
    description="List GitLab projects linked to this hackathon. Interns see only their own.",
    responses={**_401},
)
def list_projects(
    hackathon_id: int,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    result = hackathon_project_service.list_projects(db, current_user, hackathon_id)
    return [HackathonProjectRecord(**r) for r in result]


@router.delete(
    "/{hackathon_id}/projects/{project_id}",
    status_code=204,
    summary="Unlink Project",
    description="Remove a project link from the hackathon. Interns can only unlink their own.",
    responses={**_401, 403: {"description": "Intern, mentor, or admin access required."}, **_404},
)
def unlink_project(
    hackathon_id: int,
    project_id: int,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    hackathon_project_service.unlink_project(db, current_user, hackathon_id, project_id)


# ── contributions ──


@router.get(
    "/{hackathon_id}/projects/{project_id}/contributions",
    response_model=HackathonContributionsResponse,
    summary="Contribution %",
    description=(
        "Get contribution breakdown and percentage for each team member linked to a hackathon project. "
        "Contributions are scoped to the hackathon date range."
    ),
    responses={**_401, **_404},
)
def get_contributions(
    hackathon_id: int,
    project_id: int,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
    gl_client: GitLabClient = Depends(get_gitlab_client),
):
    return hackathon_contribution_service.get_contributions(
        db,
        gl_client,
        current_user,
        hackathon_id,
        project_id,
    )
