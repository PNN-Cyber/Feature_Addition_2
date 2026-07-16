from datetime import datetime
from typing import Optional

from pydantic import BaseModel, Field

# ── Requests ─────────────────────────────────────────────────────────────────


class ProjectPayload(BaseModel):
    path: str = Field(
        ...,
        description="GitLab project path (e.g. 'group/repo-name') or URL.",
        json_schema_extra={"example": "tools/gitlab-compliance-checker"},
        min_length=1,
    )
    deployment_url: Optional[str] = Field(
        default=None,
        description="Live deployment URL for the project (optional).",
        json_schema_extra={"example": "https://my-app.vercel.app"},
    )
    batch_id: int = Field(..., description="Batch to associate this project with.")


# ── Responses ────────────────────────────────────────────────────────────────


class ProjectRecord(BaseModel):
    id: int
    batch_id: int
    gitlab_project_id: int
    path: str
    deployment_url: Optional[str] = None
    created_at: datetime


class ProjectListResponse(BaseModel):
    projects: list[ProjectRecord]


class AvailableProjectRecord(BaseModel):
    gitlab_project_id: int
    name: str
    name_with_namespace: str
    web_url: str
    kind: str


class AvailableProjectsResponse(BaseModel):
    personal: list[AvailableProjectRecord]
    contributed: list[AvailableProjectRecord]


class ProjectAnalyticsResponse(BaseModel):
    project_id: int
    gitlab_project_id: int
    path: str
    since: str | None = None
    until: str | None = None
    commits: int = 0
    issues_authored: int = 0
    issues_assigned: int = 0
    mrs_authored: int = 0
    mrs_merged: int = 0
    latest_pipeline_status: str | None = None
