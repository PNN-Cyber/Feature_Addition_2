import asyncio
import time
from typing import Optional

from fastapi import APIRouter, Depends, HTTPException, Query, Request, status
from fastapi.responses import StreamingResponse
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
from app.schemas.batch import ResolveProjectsRequest, ResolveProjectsResponse

# pyrefly: ignore [missing-import]
from app.schemas.roster import (
    BatchListResponse,
    BatchPayload,
    BatchRecord,
    BatchToggleTeamChangePayload,
    BatchUpdatePayload,
)

# pyrefly: ignore [missing-import]
from app.session_store import get_session
from internship_activity_tracker.application import batch_analytics_service, batch_service
from internship_activity_tracker.infrastructure.models import User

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
    "/{batch_id}/mr-description-quality",
    summary="Get Batch MR Description Quality Analytics",
    description=(
        "Returns MR description quality statistics aggregated per intern and batch-wide. "
        "Results are cached in the browser session. Use `refresh=true` to clear cache and re-query GitLab."
    ),
    responses={**_401, **_403, **_404},
)
async def get_batch_mr_description_quality(
    batch_id: int,
    request: Request,
    since: str | None = Query(default=None, description="ISO 8601 start date filter."),
    until: str | None = Query(default=None, description="ISO 8601 end date filter."),
    refresh: bool = Query(default=False, description="Clear cache and re-run all checks."),
    db: Session = Depends(get_db),
    client=Depends(get_gitlab_client),
    current_user: User = Depends(require_mentor_or_admin),
):
    # Ensure user has access to the batch
    batch_service.get_batch(db, current_user, batch_id)

    browser_session = get_session(request)
    cache_key = f"{batch_id}|{since or ''}|{until or ''}"
    cache_ttl = 10 * 60  # 10 minutes cache TTL

    if browser_session is not None and not refresh:
        with browser_session.mr_description_quality_lock:
            cached = browser_session.mr_description_quality_cache.get(cache_key)
            if cached and (time.monotonic() - cached["timestamp"] < cache_ttl):
                return cached["data"]

    # Fetch batch users
    users = batch_service.list_batch_users(db, current_user, batch_id)
    users_with_gl = [u for u in users if u.get("gitlab_username")]

    from internship_activity_tracker.infrastructure.gitlab import merge_requests

    async def fetch_user_mrs(username: str) -> list[dict]:
        import os

        is_local = os.getenv("DEBUG", "false").lower() in ("true", "1") or (
            request and request.url.hostname in ("localhost", "127.0.0.1")
        )
        if is_local:
            import random
            from datetime import datetime, timedelta

            # Deterministic seed using ascii codes sum to keep user data stable
            seed_val = sum(ord(c) for c in username)
            rng = random.Random(seed_val)

            titles = [
                "feat: add user authentication and register flow",
                "fix: resolve connection timeout on database connection",
                "docs: update installation instructions in README",
                "refactor: clean up unused dependencies",
                "test: add unit tests for streak tracking",
                "chore: bump dependencies to latest versions",
                "feat: implement dark mode support in sidebar",
                "fix: handle null values in user profile data",
                "perf: optimize database query execution plans",
            ]
            feedbacks_list = [
                ["Includes a clear description", "Mentions related issue #12"],
                ["Description is too short (< 15 chars)", "Missing issue reference"],
                ["Description is empty", "Missing implementation details", "Missing issue reference"],
                ["Includes a summary of changes", "Missing issue reference"],
            ]
            states = ["merged", "opened", "closed"]

            num_mrs = rng.randint(2, 5)
            dummy_mrs = []
            for i in range(num_mrs):
                mr_id = rng.randint(1000, 9999)
                title = rng.choice(titles)
                user_category = seed_val % 3

                if user_category == 0:
                    # High quality developer
                    score = rng.randint(82, 98)
                    quality = "High"
                    feedback = feedbacks_list[0]
                elif user_category == 1:
                    # Moderate quality developer
                    score = rng.randint(55, 78)
                    quality = "Moderate"
                    feedback = feedbacks_list[3]
                else:
                    # Low quality developer
                    score = rng.randint(15, 45)
                    quality = "Low"
                    feedback = rng.choice(feedbacks_list[1:3])

                state = rng.choice(states)
                days_ago = rng.randint(1, 15)
                created_date = (datetime.now() - timedelta(days=days_ago)).isoformat() + "Z"

                dummy_mrs.append(
                    {
                        "id": mr_id,
                        "iid": i + 1,
                        "title": title,
                        "description": "This is a mock description for testing.",
                        "project_id": 123,
                        "project_path": "corpus/corpus-client-cli",
                        "web_url": f"https://code.swecha.org/corpus/corpus-client-cli/-/merge_requests/{i + 1}",
                        "state": state,
                        "created_at": created_date,
                        "merged_at": created_date if state == "merged" else None,
                        "closed_at": created_date if state == "closed" else None,
                        "role": "Authored",
                        "upvotes": rng.randint(0, 3),
                        "user_notes_count": rng.randint(0, 5),
                        "time_stats": {"total_time_spent": rng.randint(0, 3600)},
                        "head_pipeline": {"status": "success"},
                        "desc_score": score,
                        "quality": quality,
                        "feedback": feedback,
                        "_username": username,
                        "_commit_msgs": [title],
                    }
                )
            return dummy_mrs

        try:
            mrs, _ = await asyncio.wait_for(
                merge_requests.get_user_mrs_graphql(client, username, since=since, until=until),
                timeout=20.0,
            )
            return [mr for mr in mrs if mr.get("role") == "Authored"]
        except Exception:
            return []

    # Run checks concurrently
    user_mrs_list = await asyncio.gather(*(fetch_user_mrs(u["gitlab_username"]) for u in users_with_gl))

    results = []
    total_scores = 0
    total_mrs_count = 0

    for user_dict, mrs in zip(users_with_gl, user_mrs_list, strict=False):
        total_mrs = len(mrs)
        if total_mrs == 0:
            results.append(
                {
                    "username": user_dict["gitlab_username"],
                    "name": user_dict["name"],
                    "total_mrs": 0,
                    "average_score": 0.0,
                    "distribution": {"high": 0, "moderate": 0, "low": 0},
                    "trend": "stable",
                    "lowest_mrs": [],
                }
            )
            continue

        scores = [mr.get("desc_score", 0) for mr in mrs]
        avg_score = sum(scores) / total_mrs

        total_scores += sum(scores)
        total_mrs_count += total_mrs

        # Distribution
        high = sum(1 for s in scores if s >= 80)
        moderate = sum(1 for s in scores if 50 <= s < 80)
        low = sum(1 for s in scores if s < 50)

        # Trend over time (oldest to newest)
        mrs_sorted = sorted(mrs, key=lambda x: x.get("created_at") or "")
        if len(mrs_sorted) < 2:
            trend = "stable"
        else:
            mid = len(mrs_sorted) // 2
            first_half = mrs_sorted[:mid]
            second_half = mrs_sorted[mid:]
            avg_old = sum(mr.get("desc_score", 0) for mr in first_half) / len(first_half)
            avg_new = sum(mr.get("desc_score", 0) for mr in second_half) / len(second_half)
            diff = avg_new - avg_old
            if diff > 5:
                trend = "improving"
            elif diff < -5:
                trend = "regressing"
            else:
                trend = "stable"

        # Lowest MRs
        lowest_sorted = sorted(mrs, key=lambda x: x.get("desc_score", 0))
        lowest_mrs = [
            {
                "title": mr.get("title") or "Untitled",
                "iid": mr.get("iid") or 0,
                "desc_score": mr.get("desc_score", 0),
                "quality": mr.get("quality") or "Low",
                "web_url": mr.get("web_url") or "",
            }
            for mr in lowest_sorted[:3]
        ]

        results.append(
            {
                "username": user_dict["gitlab_username"],
                "name": user_dict["name"],
                "total_mrs": total_mrs,
                "average_score": round(avg_score, 1),
                "distribution": {"high": high, "moderate": moderate, "low": low},
                "trend": trend,
                "lowest_mrs": lowest_mrs,
            }
        )

    # Summary
    active_users = [r for r in results if r["total_mrs"] > 0]
    batch_average = (total_scores / total_mrs_count) if total_mrs_count > 0 else 0

    top_performers = [
        {"username": r["username"], "name": r["name"], "score": r["average_score"]}
        for r in sorted(active_users, key=lambda x: x["average_score"], reverse=True)[:3]
    ]

    bottom_performers = [
        {"username": r["username"], "name": r["name"], "score": r["average_score"]}
        for r in sorted(active_users, key=lambda x: x["average_score"])[:3]
    ]

    payload = {
        "summary": {
            "batch_average": round(batch_average, 1),
            "top_performers": top_performers,
            "bottom_performers": bottom_performers,
        },
        "results": results,
    }

    if browser_session is not None:
        with browser_session.mr_description_quality_lock:
            browser_session.mr_description_quality_cache[cache_key] = {
                "timestamp": time.monotonic(),
                "data": payload,
            }

    return payload
