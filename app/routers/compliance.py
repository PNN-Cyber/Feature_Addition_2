from fastapi import APIRouter, Depends, Query, Request
from sqlalchemy.orm import Session

from app.dependencies import get_corpus_token, get_db, get_gitlab_client
from app.schemas.compliance import UserComplianceDetailResponse, UserProfileEnvelope
from app.session_store import get_session
from internship_activity_tracker.application import compliance_service, user_service

router = APIRouter(tags=["Compliance"])

_401 = {401: {"description": "Corpus or GitLab login required."}}
_date_since = Query(
    default=None,
    description="Filter activity from this date (YYYY-MM-DD or ISO 8601).",
    examples={"default": {"summary": "Example", "value": "2025-06-01"}},
)
_date_until = Query(
    default=None,
    description="Filter activity up to this date (YYYY-MM-DD or ISO 8601).",
    examples={"default": {"summary": "Example", "value": "2025-06-30"}},
)
_project_ids_q = Query(
    default=None,
    description="Comma-separated GitLab project IDs to restrict results to.",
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
    responses=_401,
)
def get_user_compliance_profile_readme(username: str, client=Depends(get_gitlab_client)):
    return compliance_service.get_profile_readme(client, username)


@router.get(
    "/users/{username}/corpus-files",
    summary="Get Corpus Media Files",
    description=(
        "Returns Corpus media submitted by the user, grouped into audio, image, video, and file buckets. "
        "Supports the same optional `since`/`until` date filters used by the compliance views."
    ),
    response_description="Corpus media buckets for the user.",
    responses=_401,
)
def get_user_compliance_corpus_files(
    username: str,
    since: str | None = _date_since,
    until: str | None = _date_until,
    corpus_token: str = Depends(get_corpus_token),
    db: Session = Depends(get_db),
):
    mapped_user = user_service.get_user_by_username(db, username)
    corpus_username = (mapped_user or {}).get("corpus_username") or username
    return compliance_service.get_corpus_files(corpus_token, corpus_username, since=since, until=until)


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
    "/users/{username}/commits",
    summary="Get User Commits",
    description=(
        "Returns the commit list for a GitLab user filtered by an optional date range and project IDs. "
        "Commits are matched by GitLab username and email. "
        "Results are cached in the session to avoid redundant API calls within the same session."
    ),
    response_description="List of commits with project, message, date, and time slot.",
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
