"""
Pydantic schemas for the /api/weekly-performance router.
"""

from typing import Any

from pydantic import BaseModel, Field


class EventDetail(BaseModel):
    type: str = Field(
        ...,
        description="Event type: 'commit', 'mr', or 'issue'.",
        json_schema_extra={"example": "commit"},
    )
    title: str = Field(..., json_schema_extra={"example": "feat: add login page"})
    url: str = Field(..., json_schema_extra={"example": "https://code.swecha.org/group/project/-/commit/abc123"})
    timestamp: str | None = Field(default=None, json_schema_extra={"example": "2025-06-10T10:30:00Z"})


class GitLabDailyData(BaseModel):
    mrs: int = Field(
        default=0,
        description="Number of MRs created or updated on this day.",
        json_schema_extra={"example": 1},
    )
    issues: int = Field(
        default=0,
        description="Number of issues created or updated on this day.",
        json_schema_extra={"example": 2},
    )
    commits: int = Field(default=0, description="Number of commits on this day.", json_schema_extra={"example": 5})
    time_spent_seconds: int = Field(
        default=0,
        description="Total time logged on GitLab (seconds).",
        json_schema_extra={"example": 7200},
    )
    mrs_open_time: int = Field(default=0, json_schema_extra={"example": 0})
    mrs_merged_time: int = Field(default=0, json_schema_extra={"example": 0})
    issues_open_time: int = Field(default=0, json_schema_extra={"example": 0})
    issues_closed_time: int = Field(default=0, json_schema_extra={"example": 0})
    active_hours: list[int] = Field(
        default_factory=list,
        description="Hours of the day (0-23) when activity was recorded.",
        json_schema_extra={"example": [9, 10, 14]},
    )
    activity_timestamps: list[str] = Field(
        default_factory=list,
        json_schema_extra={"example": ["2025-06-10T09:15:00Z"]},
    )
    events_by_hour: dict[str, list[dict[str, Any]]] = Field(
        default_factory=dict,
        description="Activity events grouped by hour string.",
    )


class CorpusDailyData(BaseModel):
    audio_urls: list[dict[str, Any]] = Field(
        default_factory=list,
        description="Standup audio recordings submitted on this day.",
    )


class DailyData(BaseModel):
    gitlab: GitLabDailyData
    corpus: CorpusDailyData


class WeeklyActivityResponse(BaseModel):
    intern_name: str = Field(..., json_schema_extra={"example": "Alice"})
    gitlab_username: str = Field(..., json_schema_extra={"example": "alice_gl"})
    corpus_uid: str = Field(..., json_schema_extra={"example": "alice123"})
    daily_data: dict[str, DailyData] = Field(
        default_factory=dict,
        description="Activity data keyed by date string (YYYY-MM-DD).",
    )
    total_weekly_time: int = Field(
        default=0,
        description="Total time logged across the week (seconds).",
        json_schema_extra={"example": 36000},
    )
    audio_fetched: bool = Field(default=False, description="True if standup audio data was fetched from Corpus.")
    commits: list[dict[str, Any]] = Field(
        default_factory=list,
        description="Full commit list for the week (only when include_commits=true).",
    )


class WeeklyPerformanceRequest(BaseModel):
    start_date: str | None = Field(
        default=None,
        description="Start of the date range (YYYY-MM-DD). Defaults to 7 days ago if not provided.",
        json_schema_extra={"example": "2025-06-01"},
    )
    end_date: str | None = Field(
        default=None,
        description="End of the date range (YYYY-MM-DD). Defaults to today if not provided.",
        json_schema_extra={"example": "2025-06-07"},
    )
    include_commits: bool = Field(
        default=False,
        description="Set to true to include the full commit list in the response. Adds latency.",
    )


class InternWeeklyRequest(BaseModel):
    gitlab_username: str = Field(
        ..., description="GitLab username used to fetch activity.", json_schema_extra={"example": "alice_gl"}
    )
    corpus_username: str | None = Field(
        default="",
        description="Corpus username for standup audio lookup.",
        json_schema_extra={"example": "alice123"},
    )
    name: str | None = Field(
        default="", description="Display name for the response.", json_schema_extra={"example": "Alice"}
    )
    global_username: str | None = Field(
        default=None,
        description="GitHub/global username for commit matching.",
        json_schema_extra={"example": "alice_gh"},
    )
    global_email: str | None = Field(
        default=None,
        description="Email used in git commits for matching.",
        json_schema_extra={"example": "alice@gmail.com"},
    )


class BatchWeeklyRequest(BaseModel):
    interns: list[InternWeeklyRequest] = Field(..., description="List of interns to generate reports for.")
    start_date: str = Field(
        ..., description="Start of the date range (YYYY-MM-DD).", json_schema_extra={"example": "2025-06-01"}
    )
    end_date: str = Field(
        ..., description="End of the date range (YYYY-MM-DD).", json_schema_extra={"example": "2025-06-07"}
    )
    include_commits: bool = Field(default=False, description="Set to true to include full commit lists. Adds latency.")
