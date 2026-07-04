"""
Pydantic schemas for the /api/timelog-analytics router.
"""

from typing import Optional

from pydantic import BaseModel, Field


class DailyHours(BaseModel):
    date: str = Field(..., json_schema_extra={"example": "2025-06-10"})
    hours: float = Field(default=0.0, json_schema_extra={"example": 2.5})


class ProjectHours(BaseModel):
    project_id: int
    project_path: str = ""
    hours: float = 0.0


class CategoryHours(BaseModel):
    issues: float = Field(default=0.0, description="Hours logged against issues.")
    mrs: float = Field(default=0.0, description="Hours logged against merge requests.")


class InternTimelogAnalyticsResponse(BaseModel):
    gitlab_username: str
    name: str = ""
    since: str
    until: str
    total_hours: float = 0.0
    expected_hours_target: Optional[float] = Field(
        default=None, description="Expected hours for this date range, pro-rated from the batch's weekly target."
    )
    below_target: bool = False
    daily_breakdown: list[DailyHours] = Field(
        default_factory=list, description="One entry per day in the range, including zero-log days."
    )
    category_breakdown: CategoryHours = Field(default_factory=CategoryHours)
    project_breakdown: list[ProjectHours] = Field(default_factory=list)


class InternTimelogRequest(BaseModel):
    gitlab_username: str = Field(
        ..., description="GitLab username to fetch time logs for.", json_schema_extra={"example": "alice_gl"}
    )
    name: Optional[str] = Field(
        default="", description="Display name for the response.", json_schema_extra={"example": "Alice"}
    )


class BatchTimelogAnalyticsRequest(BaseModel):
    interns: list[InternTimelogRequest] = Field(..., description="Interns to generate time-log analytics for.")
    since: str = Field(
        ..., description="Start of the date range (YYYY-MM-DD).", json_schema_extra={"example": "2025-06-01"}
    )
    until: str = Field(
        ..., description="End of the date range (YYYY-MM-DD).", json_schema_extra={"example": "2025-06-07"}
    )
    batch_id: Optional[int] = Field(
        default=None, description="Batch to source the expected-weekly-hours target from."
    )


class BatchTimelogSummary(BaseModel):
    total_hours: float = 0.0
    average_hours: float = 0.0
    expected_hours_target: Optional[float] = Field(
        default=None, description="The batch's configured expected weekly hours target."
    )
    below_target_count: int = 0


class BatchTimelogAnalyticsResponse(BaseModel):
    interns: list[InternTimelogAnalyticsResponse] = Field(default_factory=list)
    batch_summary: BatchTimelogSummary = Field(default_factory=BatchTimelogSummary)
