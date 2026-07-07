"""Pydantic schemas for the /api/users/{user_id}/activity-summary endpoint."""

from __future__ import annotations

from datetime import date
from typing import Any, Optional

from pydantic import BaseModel, Field


class ActivitySummaryRequest(BaseModel):
    """Optional overrides for the summary date range.

    If omitted, the service derives the range from the intern's date_of_joining
    (or batch start_date) through today.
    """

    # pyrefly: ignore [no-matching-overload]
    start_date: Optional[date] = Field(
        default=None,
        description="Override start of the reporting period (YYYY-MM-DD). "
        "Defaults to the intern's date_of_joining, then batch start_date, then 90 days ago.",
        example="2025-01-01",
    )
    # pyrefly: ignore [no-matching-overload]
    end_date: Optional[date] = Field(
        default=None,
        description="Override end of the reporting period (YYYY-MM-DD). Defaults to today.",
        example="2025-06-30",
    )


class GitLabSectionOut(BaseModel):
    commits: int = Field(..., description="Total commits in the reporting period.")
    merge_requests: int = Field(..., description="Total merge requests opened or updated.")
    issues: int = Field(..., description="Total issues opened or updated.")
    total_time_seconds: int = Field(..., description="Total time logged on GitLab (seconds).")
    active_days: int = Field(..., description="Days with at least one GitLab contribution.")


class WorklogSectionOut(BaseModel):
    available: bool = Field(..., description="False when the worklog feature (#52) is not yet deployed.")
    total_logged: int = Field(default=0, description="Total worklog entries in the period.")
    submitted: int = Field(default=0, description="Entries in submitted or approved state.")
    approved: int = Field(default=0, description="Entries in approved state.")
    draft: int = Field(default=0, description="Entries still in draft state.")


class StandupSectionOut(BaseModel):
    available: bool = Field(
        ...,
        description="False when no Corpus token was available (standup data requires authentication).",
    )
    upload_count: int = Field(default=0, description="Total standup audio uploads.")
    days_with_data: int = Field(default=0, description="Days that had at least one standup submission.")


class SkillsSectionOut(BaseModel):
    available: bool = Field(..., description="False when the skills feature (#50) is not yet deployed.")
    count: int = Field(default=0, description="Number of skills on the intern's profile.")
    names: list[str] = Field(default_factory=list, description="Skill names reported by the intern.")


class ActivityPointsSectionOut(BaseModel):
    available: bool = Field(..., description="False when the Activity Points feature (#61) is not yet deployed.")
    completed_count: int = Field(default=0, description="Approved Activity Point entries.")
    activity_keys: list[str] = Field(default_factory=list, description="Distinct activity keys for approved entries.")


class ActivitySummaryResponse(BaseModel):
    """Response returned by POST /api/users/{user_id}/activity-summary."""

    intern_name: str = Field(..., description="Display name of the intern.")
    intern_id: int = Field(..., description="Database ID of the intern.")
    start_date: str = Field(..., description="Actual start of the reporting period (YYYY-MM-DD).")
    end_date: str = Field(..., description="Actual end of the reporting period (YYYY-MM-DD).")
    generated_at: str = Field(..., description="Timestamp when the summary was generated (IST).")
    document_type: str = Field(
        default="internship_summary",
        description="Document type identifier — for future compatibility with #64 generated_documents.",
    )
    content: str = Field(
        ...,
        description="The full summary as structured Markdown-style text. "
        "Suitable for copying directly into an extension request or progress review.",
    )
    partial: bool = Field(
        default=False,
        description="True if one or more optional data sections were unavailable at generation time.",
    )
    context: dict[str, Any] = Field(
        ...,
        description="Raw structured data that was used to generate the summary. "
        "Suitable for downstream processing (e.g., storing via #64 generated_documents).",
    )
    sections: dict[str, Any] = Field(
        default_factory=dict,
        description="Per-section availability and metric summaries.",
    )
