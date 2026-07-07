from __future__ import annotations

from datetime import date
from typing import Optional

from fastapi import APIRouter, Depends, HTTPException, Query, status
from fastapi.responses import StreamingResponse
from sqlalchemy.orm import Session

# pyrefly: ignore [missing-import]
from app.dependencies import (
    get_allowed_gitlab_usernames,
    get_current_user,
    get_db,
    get_gitlab_client,
    get_optional_corpus_token,
    require_mentor_or_admin,
)

# pyrefly: ignore [missing-import]
from app.schemas.batch import ResolveProjectsRequest, ResolveProjectsResponse

# pyrefly: ignore [missing-import]
from app.schemas.roster import (
    BatchListResponse,
    BatchPayload,
    BatchRecord,
    BatchToggleTeamChangePayload,
    BatchUpdatePayload,
)
from internship_activity_tracker.application import batch_analytics_service, batch_service
from internship_activity_tracker.infrastructure.models import User
from internship_activity_tracker.services.batch.performance_export_service import (
    export_batch_performance_csv,
)

router = APIRouter(tags=["Batches"])

_401 = {401: {"description": "Corpus login required."}}
_403 = {403: {"description": "Mentor or admin access required."}}
_404 = {404: {"description": "Batch not found."}}


@router.get(
    "/",
    response_model=BatchListResponse,
    summary="List Batches",
    description="Returns all batches visible to the current user. Admins see all batches; mentors see their assigned batches; interns see their own batch.",
    response_description="List of batches.",
    # pyrefly: ignore [bad-argument-type]
    responses=_401,
)
def list_batches(db: Session = Depends(get_db), current_user: User = Depends(get_current_user)):
    return BatchListResponse(batches=[BatchRecord(**row) for row in batch_service.list_batches(db, current_user)])


@router.post(
    "/",
    response_model=BatchRecord,
    summary="Create Batch",
    description="Create a new internship batch (cohort). Admin only. Provide a name and optional start/end dates.",
    response_description="The newly created batch.",
    responses={**_401, 403: {"description": "Admin access required."}},
)
def create_batch(payload: BatchPayload, db: Session = Depends(get_db), current_user: User = Depends(get_current_user)):
    return BatchRecord(
        **batch_service.create_batch(
            db, current_user, name=payload.name, start_date=payload.start_date, end_date=payload.end_date
        )
    )


@router.patch(
    "/{batch_id}",
    response_model=BatchRecord,
    summary="Update Batch",
    description="Update a batch's name or date range. All fields are optional — only send what you want to change.",
    response_description="The updated batch.",
    responses={**_401, **_404},
)
def update_batch(
    batch_id: int,
    payload: BatchUpdatePayload,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    return BatchRecord(
        **batch_service.update_batch(
            db, current_user, batch_id, name=payload.name, start_date=payload.start_date, end_date=payload.end_date
        )
    )


@router.patch(
    "/{batch_id}/team-change",
    response_model=BatchRecord,
    summary="Toggle Team Change",
    description="Enable or disable team join and create for interns in this batch. Admin only.",
    response_description="The updated batch.",
    responses={**_401, **_403, **_404},
)
def toggle_team_change(
    batch_id: int,
    payload: BatchToggleTeamChangePayload,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    return BatchRecord(**batch_service.set_team_change_enabled(db, current_user, batch_id, enabled=payload.enabled))


@router.delete(
    "/{batch_id}",
    summary="Delete Batch",
    description="Permanently delete a batch. Admin only. This also removes all team and user associations.",
    response_description="Status ok.",
    responses={**_401, **_404},
)
def delete_batch(batch_id: int, db: Session = Depends(get_db), current_user: User = Depends(get_current_user)):
    batch_service.delete_batch(db, current_user, batch_id)
    return {"status": "ok"}


@router.post(
    "/resolve-projects",
    response_model=ResolveProjectsResponse,
    summary="Resolve GitLab Project Paths",
    description=(
        "Takes a list of GitLab project paths (e.g. `group/repo-name`) and resolves each one to its numeric GitLab project ID. "
        "Use this before running batch analytics to get the project IDs needed for filtering. "
        "Paths that cannot be found are returned in the `failed` list."
    ),
    response_description="Resolved project IDs and list of paths that failed.",
    responses={
        **_401,
        502: {"description": "GitLab API error while resolving projects."},
    },
)
def resolve_projects(body: ResolveProjectsRequest, client=Depends(get_gitlab_client)) -> ResolveProjectsResponse:
    try:
        return ResolveProjectsResponse(**batch_analytics_service.resolve_projects(client, body.project_paths))
    except Exception as exc:
        raise HTTPException(status_code=status.HTTP_502_BAD_GATEWAY, detail=f"GitLab API error: {exc}") from exc


@router.get(
    "/stream",
    response_class=StreamingResponse,
    summary="Stream Batch Analytics",
    description=(
        "Server-Sent Events (SSE) stream that pushes per-intern GitLab data as it is fetched. "
        "Each event is a JSON object with the intern's username and their data. "
        "Use `mode=profile` for quick profile stats, `mode=commits` for commit data only, "
        "or `mode=combined` (default) for full GitLab activity including MRs, issues, and commits. "
        "Mentor/admin only."
    ),
    response_description="SSE stream — one JSON event per intern as data arrives.",
    responses={
        **_401,
        **_403,
        422: {"description": "Missing or invalid query parameters."},
    },
)
def stream_batch_analytics(
    usernames: str = Query(
        ...,
        description="Comma-separated GitLab usernames to fetch data for.",
        # pyrefly: ignore [bad-argument-type]
        examples={"default": {"summary": "Example", "value": "alice_gl,bob_gl,carol_gl"}},
    ),
    project_ids: Optional[str] = Query(
        default=None,
        description="Optional comma-separated numeric GitLab project IDs to filter results.",
        # pyrefly: ignore [bad-argument-type]
        examples={"default": {"summary": "Example", "value": "101,202"}},
    ),
    since: Optional[str] = Query(
        default=None,
        description="ISO 8601 start date filter.",
        # pyrefly: ignore [bad-argument-type]
        examples={"default": {"summary": "Example", "value": "2025-06-01"}},
    ),
    until: Optional[str] = Query(
        default=None,
        description="ISO 8601 end date filter.",
        # pyrefly: ignore [bad-argument-type]
        examples={"default": {"summary": "Example", "value": "2025-06-30"}},
    ),
    mode: str = Query(
        default="combined",
        description="Stream mode: `combined`, `profile`, or `commits`.",
        # pyrefly: ignore [bad-argument-type]
        examples={"default": {"summary": "Example", "value": "combined"}},
    ),
    db: Session = Depends(get_db),
    client=Depends(get_gitlab_client),
    current_user: User = Depends(require_mentor_or_admin),
    allowed_usernames: list[str] | None = Depends(get_allowed_gitlab_usernames),
):
    clean_usernames = [u.strip() for u in usernames.split(",") if u.strip()]
    if not clean_usernames:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY, detail="At least one username must be provided."
        )

    pid_list: Optional[list[int]] = None
    if project_ids:
        try:
            pid_list = [int(item.strip()) for item in project_ids.split(",") if item.strip()]
        except ValueError as exc:
            raise HTTPException(
                status_code=status.HTTP_422_UNPROCESSABLE_ENTITY, detail="project_ids must be comma-separated integers."
            ) from exc

    stream_factory = {
        "combined": batch_analytics_service.combined_stream,
        "profile": batch_analytics_service.profile_stream,
        "commits": batch_analytics_service.commits_stream,
    }.get(mode)
    if stream_factory is None:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY, detail="mode must be one of: combined, profile, commits."
        )

    return StreamingResponse(
        stream_factory(
            db,
            client,
            clean_usernames,
            allowed_usernames=allowed_usernames,
            since=since,
            until=until,
            project_ids=pid_list,
        ),
        media_type="text/event-stream",
        headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"},
    )


@router.get(
    "/{batch_id}/export/performance",
    response_class=StreamingResponse,
    summary="Export Batch Performance CSV",
    description=(
        "Generates a CSV file with performance data for all interns in a batch. "
        "Includes commits, MRs, issues, time logged, standup rates, corpus contributions, "
        "MR description quality scores, and leaderboard scores. "
        "Optionally filter by date range using `since` and `until`. Mentor/admin only."
    ),
    response_description="CSV file download — one row per intern.",
    responses={
        **_401,
        **_403,
        **_404,
        502: {"description": "GitLab or Corpus API error."},
    },
)
def export_batch_performance(
    batch_id: int,
    since: Optional[str] = Query(
        default=None,
        description="Start date (YYYY-MM-DD). Defaults to batch start or 30 days ago.",
        # pyrefly: ignore [bad-argument-type]
        examples={"default": {"summary": "Example", "value": "2025-06-01"}},
    ),
    until: Optional[str] = Query(
        default=None,
        description="End date (YYYY-MM-DD). Defaults to batch end or today.",
        # pyrefly: ignore [bad-argument-type]
        examples={"default": {"summary": "Example", "value": "2025-07-01"}},
    ),
    db: Session = Depends(get_db),
    client=Depends(get_gitlab_client),
    current_user: User = Depends(require_mentor_or_admin),
    corpus_token: str | None = Depends(get_optional_corpus_token),
):
    batch = batch_service.get_batch(db, current_user, batch_id)
    safe_name = batch.name.replace("/", "_").replace("\\", "_")
    today_str = date.today().isoformat()
    filename = f"{safe_name}_performance_{today_str}.csv"

    csv_content = export_batch_performance_csv(
        db,
        current_user,
        client,
        batch_id,
        corpus_token,
        since=since,
        until=until,
    )
    csv_bytes = csv_content.encode("utf-8-sig")

    return StreamingResponse(
        iter([csv_bytes]),
        media_type="text/csv",
        headers={
            "Content-Disposition": f'attachment; filename="{filename}"',
            "Content-Length": str(len(csv_bytes)),
        },
    )
