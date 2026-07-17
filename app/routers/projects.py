from typing import Optional

from fastapi import APIRouter, Depends, HTTPException, Query
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

# pyrefly: ignore [missing-import]
from app.dependencies import get_current_user, get_db, get_gitlab_client, get_gitlab_identity

# pyrefly: ignore [missing-import]
<<<<<<< HEAD
from app.schemas.project import ProjectListResponse, ProjectPayload, ProjectRecord

from internship_activity_tracker.application import (
    project_service,
    project_analytics_service,
)

=======
from app.schemas.project import (
    AvailableProjectsResponse,
    ProjectAnalyticsResponse,
    ProjectListResponse,
    ProjectPayload,
    ProjectRecord,
)
from internship_activity_tracker.application import project_service
>>>>>>> main
from internship_activity_tracker.application.exceptions import AppError
from internship_activity_tracker.infrastructure.models import User

router = APIRouter(tags=["Projects"])

_401 = {401: {"description": "Login required."}}
_403 = {403: {"description": "Admin or mentor access required."}}
_404 = {404: {"description": "Project not found."}}


@router.get(
    "/",
    response_model=ProjectListResponse,
    summary="List Projects",
    description="List GitLab project references. Optionally filter by batch_id.",
)
def list_projects(
    batch_id: int | None = Query(default=None, description="Filter by batch ID."),
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    return ProjectListResponse(
        projects=[
            ProjectRecord(**row)
            for row in project_service.list_projects(
                db,
                current_user,
                batch_id,
            )
        ]
    )


@router.post(
    "/",
    response_model=ProjectRecord,
    summary="Create Project Reference",
<<<<<<< HEAD
    description="Create a GitLab project reference.",
    responses={**_401, **_403, 409: {"description": "Duplicate or batch access conflict."}},
=======
    description="Create a GitLab project reference. Resolves the provided path via GitLab API and links it to a batch.",
    responses={**_401, 409: {"description": "Duplicate or batch access conflict."}},
>>>>>>> main
)
def create_project(
    payload: ProjectPayload,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
    client=Depends(get_gitlab_client),
):
    try:
        return ProjectRecord(
            **project_service.create_project(
                db,
                current_user,
                client,
                payload.batch_id,
                payload.path,
                payload.deployment_url,
            )
        )
    except AppError as exc:
        raise HTTPException(
            status_code=exc.status_code,
            detail=exc.message,
        ) from exc


@router.get(
    "/available",
    response_model=AvailableProjectsResponse,
    summary="List Available GitLab Projects",
    description="Fetch all GitLab projects available to the current user from their linked GitLab account, separated into personal and contributed projects.",
)
def available_projects(
    client=Depends(get_gitlab_client),
    gitlab_user=Depends(get_gitlab_identity),
):
    result = project_service.get_available_projects(client, gitlab_user.get("id"), gitlab_user.get("username"))
    return AvailableProjectsResponse(**result)


@router.get(
    "/{project_id}",
    response_model=ProjectRecord,
    summary="Get Project Reference",
    description="Get a single GitLab project reference by ID.",
    responses={**_401, **_404},
)
def get_project(
    project_id: int,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    try:
        return ProjectRecord(
            **project_service.get_project(
                db,
                current_user,
                project_id,
            )
        )
    except AppError as exc:
        raise HTTPException(
            status_code=exc.status_code,
            detail=exc.message,
        ) from exc


@router.get(
    "/{project_id}/analytics",
    summary="Get Project Analytics",
    description="Fetch GitLab analytics for a project.",
)
async def get_project_analytics(
    project_id: int,
    since: str | None = Query(default=None),
    until: str | None = Query(default=None),
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
    client=Depends(get_gitlab_client),
):
    try:
        project = project_service.get_project(
            db,
            current_user,
            project_id,
        )

        return await project_analytics_service.get_project_analytics(
            client,
            [],
            project["gitlab_project_id"],
            project["path"],
            project_id,
            since,
            until,
        )

    except AppError as exc:
        raise HTTPException(
            status_code=exc.status_code,
            detail=exc.message,
        ) from exc


@router.get(
    "/{project_id}/analytics",
    response_model=ProjectAnalyticsResponse,
    summary="Get Project Analytics",
    description="Fetch aggregated GitLab analytics for a project across all batch members: commits, issues (authored/assigned), MRs (authored/merged), and latest pipeline status.",
)
def get_project_analytics(
    project_id: int,
    since: str | None = Query(default=None, description="ISO 8601 start date."),
    until: str | None = Query(default=None, description="ISO 8601 end date."),
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
    client=Depends(get_gitlab_client),
):
    try:
        return ProjectAnalyticsResponse(
            **project_service.get_project_analytics(db, current_user, client, project_id, since, until)
        )
    except AppError as exc:
        raise HTTPException(status_code=exc.status_code, detail=exc.message) from exc


class UpdateProjectPayload(BaseModel):
    deployment_url: Optional[str] = Field(default=None, description="Live deployment URL for the project.")


@router.patch(
    "/{project_id}",
    response_model=ProjectRecord,
    summary="Update Project Reference",
    description="Update a GitLab project reference (e.g. add a deployment URL).",
    responses={**_401, **_404},
)
def update_project(
    project_id: int,
    payload: UpdateProjectPayload,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    try:
        return ProjectRecord(
            **project_service.update_project(db, current_user, project_id, deployment_url=payload.deployment_url)
        )
    except AppError as exc:
        raise HTTPException(status_code=exc.status_code, detail=exc.message) from exc


@router.delete(
    "/{project_id}",
    summary="Delete Project Reference",
    description="Remove a GitLab project reference. Admin or mentor only.",
    responses={**_401, **_403, **_404},
)
def delete_project(
    project_id: int,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    try:
        project_service.delete_project(
            db,
            current_user,
            project_id,
        )
    except AppError as exc:
        raise HTTPException(
            status_code=exc.status_code,
            detail=exc.message,
        ) from exc

    return {"status": "ok"}