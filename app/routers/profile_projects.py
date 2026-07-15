import os
from typing import Generator

from fastapi import APIRouter, Depends, Header, Request
from sqlalchemy.orm import Session

# pyrefly: ignore [missing-import]
from app.dependencies import _IS_DEV, DEFAULT_GITLAB_URL, get_current_user, get_db

# pyrefly: ignore [missing-import]
from app.schemas.profile_project import (
    ProfileProjectCreatePayload,
    ProfileProjectRecord,
    ProfileProjectUpdatePayload,
)

# pyrefly: ignore [missing-import]
from app.session_store import get_session
from internship_activity_tracker.application import profile_project_service
from internship_activity_tracker.infrastructure.gitlab.client import GitLabClient
from internship_activity_tracker.infrastructure.models import User

router = APIRouter(tags=["Profile Projects"])

_401 = {401: {"description": "Corpus login required."}}


def get_optional_gitlab_client(
    request: Request,
    x_gitlab_token: str | None = Header(default=None, include_in_schema=False),
) -> Generator[GitLabClient | None, None, None]:
    browser_session = get_session(request)
    client: GitLabClient | None = None
    try:
        if _IS_DEV and x_gitlab_token:
            client = GitLabClient(DEFAULT_GITLAB_URL, x_gitlab_token, is_oauth=False)
        elif browser_session and browser_session.gitlab_token:
            client = GitLabClient(
                browser_session.gitlab_url or DEFAULT_GITLAB_URL,
                browser_session.gitlab_token,
                is_oauth=browser_session.gitlab_auth_type == "oauth",
            )
        else:
            fallback_token = os.getenv("GITLAB_TOKEN", "").strip()
            if fallback_token:
                client = GitLabClient(DEFAULT_GITLAB_URL, fallback_token)
    except Exception:
        pass

    try:
        yield client
    finally:
        if client is not None:
            client.close()


@router.get(
    "",
    response_model=list[ProfileProjectRecord],
    summary="List Projects",
    description="Returns a list of profile projects for the specified user or the authenticated user.",
    # pyrefly: ignore [bad-argument-type]
    responses=_401,
)
def list_projects(
    user_id: int | None = None,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    projects = profile_project_service.list_projects(db, current_user, user_id=user_id)
    return [ProfileProjectRecord(**p) for p in projects]


@router.post(
    "",
    response_model=ProfileProjectRecord,
    summary="Create Project",
    description="Creates a new profile project for the authenticated intern.",
    responses={
        **_401,
        403: {"description": "Only interns can create profile projects."},
    },
)
def create_project(
    payload: ProfileProjectCreatePayload,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
    gl_client: GitLabClient | None = Depends(get_optional_gitlab_client),
):
    result = profile_project_service.create_project(
        db, current_user, payload.model_dump(exclude_unset=True), gl_client=gl_client
    )
    return ProfileProjectRecord(**result)


@router.patch(
    "/{id}",
    response_model=ProfileProjectRecord,
    summary="Update Project",
    description="Updates an existing profile project.",
    responses={
        **_401,
        404: {"description": "Project not found."},
        403: {"description": "Permission denied."},
    },
)
def update_project(
    id: int,
    payload: ProfileProjectUpdatePayload,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
    gl_client: GitLabClient | None = Depends(get_optional_gitlab_client),
):
    result = profile_project_service.update_project(
        db, current_user, id, payload.model_dump(exclude_unset=True), gl_client=gl_client
    )
    return ProfileProjectRecord(**result)


@router.delete(
    "/{id}",
    summary="Delete Project",
    description="Deletes a profile project.",
    responses={
        **_401,
        404: {"description": "Project not found."},
        403: {"description": "Permission denied."},
    },
)
def delete_project(
    id: int,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    profile_project_service.delete_project(db, current_user, id)
    return {"status": "ok"}
