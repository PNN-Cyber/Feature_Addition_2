from datetime import date
from typing import Optional
from urllib.parse import urlparse

from pydantic import BaseModel, Field, field_validator, model_validator
from typing_extensions import Self


def validate_url(url: str | None) -> str | None:
    if not url or not url.strip():
        return None
    parsed = urlparse(url.strip())
    if not parsed.scheme or not parsed.netloc:
        raise ValueError("Invalid URL format. Must start with http:// or https://")
    return url.strip()


class ProfileProjectCreatePayload(BaseModel):
    title: str = Field(..., max_length=255, min_length=1, description="Title of the project.")
    description: Optional[str] = Field(default=None, description="Description of the project.")
    tech_stack: Optional[list[str]] = Field(default=None, description="List of technologies used.")
    project_url: Optional[str] = Field(default=None, max_length=500, description="URL to the live project.")
    repo_url: Optional[str] = Field(default=None, max_length=500, description="URL to the repository.")
    gitlab_project_path: Optional[str] = Field(
        default=None, max_length=255, description="GitLab project path (e.g. namespace/project-name)."
    )
    start_date: Optional[date] = Field(default=None, description="Start date of the project (YYYY-MM-DD).")
    end_date: Optional[date] = Field(default=None, description="End date of the project (YYYY-MM-DD).")

    @field_validator("project_url", "repo_url")
    @classmethod
    def validate_urls(cls, v: str | None) -> str | None:
        return validate_url(v)

    @model_validator(mode="after")
    def validate_dates(self) -> Self:
        if self.start_date and self.end_date and self.start_date > self.end_date:
            raise ValueError("Start date must be before or equal to end date.")
        return self


class ProfileProjectUpdatePayload(BaseModel):
    title: Optional[str] = Field(default=None, max_length=255, min_length=1)
    description: Optional[str] = Field(default=None)
    tech_stack: Optional[list[str]] = Field(default=None)
    project_url: Optional[str] = Field(default=None, max_length=500)
    repo_url: Optional[str] = Field(default=None, max_length=500)
    gitlab_project_path: Optional[str] = Field(default=None, max_length=255)
    start_date: Optional[date] = Field(default=None)
    end_date: Optional[date] = Field(default=None)

    @field_validator("project_url", "repo_url")
    @classmethod
    def validate_urls(cls, v: str | None) -> str | None:
        return validate_url(v)

    @model_validator(mode="after")
    def validate_dates(self) -> Self:
        if self.start_date and self.end_date and self.start_date > self.end_date:
            raise ValueError("Start date must be before or equal to end date.")
        return self


class ProfileProjectRecord(BaseModel):
    id: int
    user_id: int
    title: str
    description: Optional[str] = None
    tech_stack: Optional[list[str]] = None
    project_url: Optional[str] = None
    repo_url: Optional[str] = None
    gitlab_project_path: Optional[str] = None
    start_date: Optional[str] = None
    end_date: Optional[str] = None
