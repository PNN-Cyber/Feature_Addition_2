from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy.orm import Session

# pyrefly: ignore [missing-import]
from app.dependencies import get_current_user, get_db, get_gitlab_client

# pyrefly: ignore [missing-import]
from app.schemas.project import ProjectListResponse, ProjectPayload, ProjectRecord

from internship_activity_tracker.application import (
    project_service,
    project_analytics_service,
)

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
    description="Create a GitLab project reference.",
    responses={**_401, **_403, 409: {"description": "Duplicate or batch access conflict."}},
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