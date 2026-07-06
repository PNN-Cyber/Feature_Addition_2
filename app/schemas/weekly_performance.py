"""
Pydantic schemas for the /api/weekly-performance router.
"""

from typing import Any, Dict, List, Optional

from pydantic import BaseModel, Field


class EventDetail(BaseModel):
    # pyrefly: ignore [no-matching-overload]
    type: str = Field(..., description="Event type: 'commit', 'mr', or 'issue'.", example="commit")
    # pyrefly: ignore [no-matching-overload]
    title: str = Field(..., example="feat: add login page")
    # pyrefly: ignore [no-matching-overload]
    url: str = Field(..., example="https://code.swecha.org/group/project/-/commit/abc123")
    # pyrefly: ignore [no-matching-overload]
    timestamp: Optional[str] = Field(default=None, example="2025-06-10T10:30:00Z")


class GitLabDailyData(BaseModel):
    # pyrefly: ignore [no-matching-overload]
    mrs: int = Field(default=0, description="Number of MRs created or updated on this day.", example=1)
    # pyrefly: ignore [no-matching-overload]
    issues: int = Field(default=0, description="Number of issues created or updated on this day.", example=2)
    # pyrefly: ignore [no-matching-overload]
    commits: int = Field(default=0, description="Number of commits on this day.", example=5)
    # pyrefly: ignore [no-matching-overload]
    time_spent_seconds: int = Field(default=0, description="Total time logged on GitLab (seconds).", example=7200)
    # pyrefly: ignore [no-matching-overload]
    mrs_open_time: int = Field(default=0, example=0)
    # pyrefly: ignore [no-matching-overload]
    mrs_merged_time: int = Field(default=0, example=0)
    # pyrefly: ignore [no-matching-overload]
    issues_open_time: int = Field(default=0, example=0)
    # pyrefly: ignore [no-matching-overload]
    issues_closed_time: int = Field(default=0, example=0)
    # pyrefly: ignore [no-matching-overload]
    active_hours: List[int] = Field(
        default=[], description="Hours of the day (0-23) when activity was recorded.", example=[9, 10, 14]
    )
    # pyrefly: ignore [no-matching-overload]
    activity_timestamps: List[str] = Field(default=[], example=["2025-06-10T09:15:00Z"])
    events_by_hour: Dict[str, List[Dict[str, Any]]] = Field(
        default={}, description="Activity events grouped by hour string."
    )


class CorpusDailyData(BaseModel):
    audio_urls: List[Dict[str, Any]] = Field(default=[], description="Standup audio recordings submitted on this day.")


class DailyData(BaseModel):
    gitlab: GitLabDailyData
    corpus: CorpusDailyData


class WeeklyActivityResponse(BaseModel):
    # pyrefly: ignore [no-matching-overload]
    intern_name: str = Field(..., example="Alice")
    # pyrefly: ignore [no-matching-overload]
    gitlab_username: str = Field(..., example="alice_gl")
    # pyrefly: ignore [no-matching-overload]
    corpus_uid: str = Field(..., example="alice123")
    daily_data: Dict[str, DailyData] = Field(default={}, description="Activity data keyed by date string (YYYY-MM-DD).")
    # pyrefly: ignore [no-matching-overload]
    total_weekly_time: int = Field(default=0, description="Total time logged across the week (seconds).", example=36000)
    audio_fetched: bool = Field(default=False, description="True if standup audio data was fetched from Corpus.")
    commits: List[Dict[str, Any]] = Field(
        default=[], description="Full commit list for the week (only when include_commits=true)."
    )


class WeeklyPerformanceRequest(BaseModel):
    # pyrefly: ignore [no-matching-overload]
    start_date: Optional[str] = Field(
        default=None,
        description="Start of the date range (YYYY-MM-DD). Defaults to 7 days ago if not provided.",
        example="2025-06-01",
    )
    # pyrefly: ignore [no-matching-overload]
    end_date: Optional[str] = Field(
        default=None,
        description="End of the date range (YYYY-MM-DD). Defaults to today if not provided.",
        example="2025-06-07",
    )
    include_commits: bool = Field(
        default=False,
        description="Set to true to include the full commit list in the response. Adds latency.",
    )


class InternWeeklyRequest(BaseModel):
    gitlab_username: str = Field(
        ..., description="GitLab username used to fetch activity.", json_schema_extra={"example": "alice_gl"}
    )
    corpus_username: Optional[str] = Field(
        default="",
        description="Corpus username for standup audio lookup.",
        json_schema_extra={"example": "alice123"},
    )
    name: Optional[str] = Field(
        default="", description="Display name for the response.", json_schema_extra={"example": "Alice"}
    )
    global_username: Optional[str] = Field(
        default=None,
        description="GitHub/global username for commit matching.",
        json_schema_extra={"example": "alice_gh"},
    )
    global_email: Optional[str] = Field(
        default=None,
        description="Email used in git commits for matching.",
        json_schema_extra={"example": "alice@gmail.com"},
    )


class BatchWeeklyRequest(BaseModel):
    interns: List[InternWeeklyRequest] = Field(..., description="List of interns to generate reports for.")
    start_date: str = Field(
        ..., description="Start of the date range (YYYY-MM-DD).", json_schema_extra={"example": "2025-06-01"}
    )
    end_date: str = Field(
        ..., description="End of the date range (YYYY-MM-DD).", json_schema_extra={"example": "2025-06-07"}
    )
    include_commits: bool = Field(default=False, description="Set to true to include full commit lists. Adds latency.")


class WeeklyWorklogApprovalResponse(BaseModel):
    id: int = Field(..., description="Approval record ID.")
    intern_id: int = Field(..., description="ID of the intern whose worklog is being approved.")
    intern_name: str = Field(..., description="Name of the intern.")
    gitlab_username: str = Field(..., description="GitLab username of the intern.")
    # pyrefly: ignore [no-matching-overload]
    week_start_date: str = Field(
        ..., description="Start date of the week (ISO format, Monday).", example="2025-06-02"
    )
    # pyrefly: ignore [no-matching-overload]
    status: str = Field(
        ..., description="Approval status: 'pending', 'approved', or 'rejected'.", example="pending"
    )
    approver_id: Optional[int] = Field(default=None, description="ID of the approver (mentor/faculty).")
    approver_name: Optional[str] = Field(default=None, description="Name of the approver.")
    approved_at: Optional[str] = Field(
        default=None, description="Timestamp when worklog was approved (ISO datetime)."
    )
    rejection_reason: Optional[str] = Field(
        default=None, description="Reason for rejection if rejected."
    )
    created_at: str = Field(..., description="When the approval record was created (ISO datetime).")
    updated_at: str = Field(..., description="When the approval record was last updated (ISO datetime).")


class ApproveWorklogRequest(BaseModel):
    # pyrefly: ignore [no-matching-overload]
    week_start_date: str = Field(
        ..., description="Start date of the week to approve (YYYY-MM-DD).", example="2025-06-02"
    )


class RejectWorklogRequest(BaseModel):
    # pyrefly: ignore [no-matching-overload]
    week_start_date: str = Field(
        ..., description="Start date of the week to reject (YYYY-MM-DD).", example="2025-06-02"
    )
    # pyrefly: ignore [no-matching-overload]
    rejection_reason: str = Field(
        ..., description="Reason for rejection.", example="Insufficient commits this week"
    )
