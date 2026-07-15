from datetime import datetime

from pydantic import BaseModel, Field

# ── Requests ─────────────────────────────────────────────────────────────────


class ProjectPayload(BaseModel):
    path: str = Field(
        ...,
        description="GitLab project path (e.g. 'group/repo-name') or URL.",
        json_schema_extra={"example": "tools/gitlab-compliance-checker"},
        min_length=1,
    )
    url: str = Field(
        ...,
        description="Live GitLab project URL.",
        json_schema_extra={"example": "https://code.swecha.org/tools/gitlab-compliance-checker"},
    )
    batch_id: int = Field(..., description="Batch to associate this project with.")


# ── Responses ────────────────────────────────────────────────────────────────


class ProjectRecord(BaseModel):
    id: int
    batch_id: int
    gitlab_project_id: int
    path: str
    url: str
    created_at: datetime


class ProjectListResponse(BaseModel):
    projects: list[ProjectRecord]
