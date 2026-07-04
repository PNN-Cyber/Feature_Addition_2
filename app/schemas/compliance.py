from typing import Any

from pydantic import BaseModel, Field


class HealthResponse(BaseModel):
    status: str
    connected: bool
    gitlab_url: str
    role: str = "intern"
    user: dict[str, Any] | None = None


class GitlabStatusResponse(BaseModel):
    status: str
    connected: bool
    gitlab_url: str
    user: dict[str, Any] | None = None
    profile: dict[str, Any] | None = None


class UserProfileEnvelope(BaseModel):
    user: dict[str, Any] = Field(default_factory=dict)
    projects_count: int = 0
    groups_count: int = 0
    open_merge_requests: int = 0
    open_issues: int = 0
    issues_details: dict[str, Any] = Field(default_factory=dict)
    issues_list: list[dict[str, Any]] = Field(default_factory=list)
    profile_readme: dict[str, Any] = Field(default_factory=dict)


class UserComplianceDetailResponse(BaseModel):
    profile: dict[str, Any] = Field(default_factory=dict)
    commits: dict[str, Any] = Field(default_factory=dict)


class BatchReadmeComplianceIntern(BaseModel):
    id: int = Field(..., json_schema_extra={"example": 12})
    name: str = Field(..., json_schema_extra={"example": "Alice"})
    gitlab_username: str = Field(..., json_schema_extra={"example": "alice_gl"})
    exists: bool = Field(..., json_schema_extra={"example": True})
    url: str | None = Field(
        default=None, json_schema_extra={"example": "https://code.swecha.org/alice_gl/alice_gl/-/blob/main/README.md"}
    )
    docs_url: str | None = Field(
        default=None, json_schema_extra={"example": "https://docs.gitlab.com/ee/user/profile/#add-a-profile-readme"}
    )


class BatchReadmeComplianceResponse(BaseModel):
    total: int = Field(..., json_schema_extra={"example": 40})
    completed: int = Field(..., json_schema_extra={"example": 18})
    percentage: float = Field(..., json_schema_extra={"example": 45.0})
    interns: list[BatchReadmeComplianceIntern] = Field(default_factory=list)
