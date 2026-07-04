from fastapi import APIRouter, Depends, HTTPException, Query, Request
from sqlalchemy import select
from sqlalchemy.orm import Session

# pyrefly: ignore [missing-import]
from app.dependencies import get_corpus_token, get_current_user, get_db, get_gitlab_client, require_mentor_or_admin

# pyrefly: ignore [missing-import]
from app.schemas.compliance import BatchReadmeComplianceResponse, UserComplianceDetailResponse

# pyrefly: ignore [missing-import]
from app.session_store import get_session
from internship_activity_tracker.application import compliance_service, user_service
from internship_activity_tracker.infrastructure.corpus.client import CorpusClient
from internship_activity_tracker.infrastructure.models import User

router = APIRouter(tags=["Compliance"])

_401 = {401: {"description": "Corpus or GitLab login required."}}
_403 = {403: {"description": "Mentor or admin access required."}}
_date_since = Query(
    default=None,
    description="Filter activity from this date (YYYY-MM-DD or ISO 8601).",
    # pyrefly: ignore [bad-argument-type]
    examples={"default": {"summary": "Example", "value": "2025-06-01"}},
)
_date_until = Query(
    default=None,
    description="Filter activity up to this date (YYYY-MM-DD or ISO 8601).",
    # pyrefly: ignore [bad-argument-type]
    examples={"default": {"summary": "Example", "value": "2025-06-30"}},
)
_project_ids_q = Query(
    default=None,
    description="Comma-separated GitLab project IDs to restrict results to.",
    # pyrefly: ignore [bad-argument-type]
    examples={"default": {"summary": "Example", "value": "101,202"}},
)


@router.get(
    "/users/{username}/profile",
    summary="Get User Profile",
    description=(
        "Returns a GitLab user's full profile — personal and contributed projects, groups, "
        "MR list with roles and stats, issue list with roles and stats. "
        "Optionally scope MRs and issues by date range using `since`/`until`, "
        "and restrict to specific projects using `project_ids`."
    ),
    response_description="User profile summary from GitLab.",
    # pyrefly: ignore [bad-argument-type]
    responses=_401,
)
def get_user_compliance_profile(
    username: str,
    request: Request,
    since: str | None = _date_since,
    until: str | None = _date_until,
    project_ids: str | None = _project_ids_q,
    client=Depends(get_gitlab_client),
):
    parsed_project_ids = [int(item) for item in project_ids.split(",") if item.strip()] if project_ids else None
    return compliance_service.get_gitlab_profile(
        client, username, browser_session=get_session(request), since=since, until=until, project_ids=parsed_project_ids
    )


@router.get(
    "/users/{username}/profile-readme",
    summary="Get Profile README",
    description=(
        "Checks whether the GitLab user has a personal profile README "
        "(a repo named `username/username` with a README.md). "
        "Returns the URL if it exists."
    ),
    response_description="README existence and URL.",
    # pyrefly: ignore [bad-argument-type]
    responses=_401,
)
def get_user_compliance_profile_readme(username: str, client=Depends(get_gitlab_client)):
    return compliance_service.get_profile_readme(client, username)


@router.get(
    "/users/{username}",
    response_model=UserComplianceDetailResponse,
    summary="Get Full Compliance Detail",
    description=(
        "Returns the preferred all-in-one compliance payload for a GitLab user. "
        "Checks MRs and issues against quality rules: semantic commit messages, "
        "MR descriptions filled, issues linked, time logged, unit tests present, "
        "pipeline status, internal review done, and merge duration. "
        "Also includes commit data and auxiliary compliance assets such as the profile README "
        "and Corpus media buckets so the frontend can avoid separate follow-up requests. "
        "Optionally filter by date range and specific project IDs."
    ),
    response_description="Compliance detail with MR and issue quality metrics.",
    # pyrefly: ignore [bad-argument-type]
    responses=_401,
)
def get_user_compliance_detail(
    username: str,
    request: Request,
    since: str | None = _date_since,
    until: str | None = _date_until,
    project_ids: str | None = _project_ids_q,
    corpus_token: str = Depends(get_corpus_token),
    db: Session = Depends(get_db),
    client=Depends(get_gitlab_client),
):
    parsed_project_ids = [int(item) for item in project_ids.split(",") if item.strip()] if project_ids else None
    mapped_user = user_service.get_user_by_username(db, username)
    corpus_username = (mapped_user or {}).get("corpus_username") or username
    return UserComplianceDetailResponse(
        **compliance_service.get_user_detail(
            client,
            username,
            since=since,
            until=until,
            project_ids=parsed_project_ids,
            browser_session=get_session(request),
            corpus_token=corpus_token,
            corpus_username=corpus_username,
        )
    )


@router.get(
    "/users/{username}/corpus-files",
    summary="Get User Corpus Files",
    description=(
        "Returns all Corpus records uploaded by a user, classified by media type: "
        "audio, video, image, and file/document. "
        "Looks up the user's corpus_username from the local DB using their GitLab username. "
        "Optionally filter by date range using `since`/`until`."
    ),
    response_description="Corpus records grouped by media type.",
    responses={**_401, 404: {"description": "User not found in local DB."}},
)
def get_user_corpus_files(
    username: str,
    since: str | None = _date_since,
    until: str | None = _date_until,
    corpus_token: str = Depends(get_corpus_token),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    _ = current_user
    row = db.scalar(select(User).where(User.gitlab_username == username))
    if row is None:
        raise HTTPException(status_code=404, detail=f"User '{username}' not found in local DB.")
    if not row.corpus_username:
        raise HTTPException(status_code=404, detail=f"User '{username}' has no corpus_username configured.")

    corpus_username = row.corpus_username
    client = CorpusClient()
    client.token = corpus_token
    try:
        records = client.fetch_records(corpus_username, start_date=since, end_date=until)
    except Exception as exc:
        raise HTTPException(status_code=502, detail=f"Corpus API error: {exc}") from exc

    buckets = client.extract_all_media(records)
    return {
        "corpus_username": corpus_username,
        "total": sum(len(v) for v in buckets.values()),
        "audio": buckets["audio"],
        "video": buckets["video"],
        "image": buckets["image"],
        "text": buckets["text"],
        "file": buckets["file"],
    }


@router.get(
    "/users/{username}/commits",
    summary="Get User Commits",
    description=(
        "Returns the commit list for a GitLab user filtered by an optional date range and project IDs. "
        "Commits are matched by GitLab username and email. "
        "Results are cached in the session to avoid redundant API calls within the same session."
    ),
    response_description="List of commits with project, message, date, and time slot.",
    # pyrefly: ignore [bad-argument-type]
    responses=_401,
)
def get_user_compliance_commits(
    username: str,
    request: Request,
    since: str | None = _date_since,
    until: str | None = _date_until,
    project_ids: str | None = _project_ids_q,
    client=Depends(get_gitlab_client),
):
    parsed_project_ids = [int(item) for item in project_ids.split(",") if item.strip()] if project_ids else None
    return compliance_service.get_user_commits(
        client, username, since=since, until=until, project_ids=parsed_project_ids, browser_session=get_session(request)
    )


@router.get(
    "/batches/{batch_id}/readme-compliance",
    response_model=BatchReadmeComplianceResponse,
    summary="Get Batch Profile README Compliance",
    description=(
        "Checks whether each intern in the batch has created their GitLab Profile README "
        "(a repo named `username/username` with a README.md). "
        "Returns batch statistics and compliance details per intern. "
        "Mentors/admins only."
    ),
    response_description="Batch README compliance report.",
    responses={**_401, **_403},
)
def get_batch_readme_compliance(
    batch_id: int,
    request: Request,
    refresh: bool = Query(default=False, description="Force a full re-check by invalidating the session cache."),
    db: Session = Depends(get_db),
    client=Depends(get_gitlab_client),
    current_user: User = Depends(require_mentor_or_admin),
):
    return compliance_service.get_batch_readme_compliance(
        db,
        current_user,
        client,
        batch_id,
        browser_session=get_session(request),
        refresh=refresh,
    )
