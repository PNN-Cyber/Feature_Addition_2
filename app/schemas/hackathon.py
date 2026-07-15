from datetime import datetime
from typing import Optional

from pydantic import BaseModel, Field

# ── payloads ──


class HackathonPayload(BaseModel):
    name: str = Field(..., description="Hackathon name.", json_schema_extra={"example": "Summer Hackathon 2026"})
    description: Optional[str] = Field(default=None, description="Description of the hackathon.")
    batch_id: Optional[int] = Field(default=None, description="Optional batch association.")
    start_date: datetime = Field(..., description="Start date/time.")
    end_date: datetime = Field(..., description="End date/time.")
    max_team_size: int = Field(default=1, ge=1, description="Maximum participants per team.")


class HackathonUpdatePayload(BaseModel):
    name: Optional[str] = None
    description: Optional[str] = None
    batch_id: Optional[int] = None
    start_date: Optional[datetime] = None
    end_date: Optional[datetime] = None
    max_team_size: Optional[int] = Field(default=None, ge=1)
    status: Optional[str] = Field(default=None, pattern=r"^(draft|active|completed|cancelled)$")


class HackathonPhasePayload(BaseModel):
    name: str = Field(..., description="Phase name.", json_schema_extra={"example": "Ideation"})
    description: Optional[str] = None
    order: int = Field(default=0, ge=0)
    submission_deadline: datetime = Field(..., description="Deadline for this phase.")
    max_score: float = Field(default=100.0, gt=0)


class HackathonPhaseUpdatePayload(BaseModel):
    name: Optional[str] = None
    description: Optional[str] = None
    order: Optional[int] = Field(default=None, ge=0)
    submission_deadline: Optional[datetime] = None
    max_score: Optional[float] = Field(default=None, gt=0)


class HackathonSubmissionPayload(BaseModel):
    file_urls: Optional[list[str]] = Field(default=None, description="URLs to submitted files.")
    notes: Optional[str] = None


class HackathonScorePayload(BaseModel):
    score: float = Field(..., gt=0, description="Score awarded for this submission.")
    notes: Optional[str] = None


# ── records ──


class HackathonPhaseRecord(BaseModel):
    id: int
    hackathon_id: int
    name: str
    description: Optional[str] = None
    order: int
    submission_deadline: datetime
    max_score: float
    remaining_time: Optional[str] = Field(default=None, description="Human-readable time until deadline.")
    submission_status: Optional[str] = Field(
        default=None, description="Current user's status: submitted / scored / none"
    )


class HackathonRecord(BaseModel):
    id: int
    name: str
    description: Optional[str] = None
    batch_id: Optional[int] = None
    start_date: datetime
    end_date: datetime
    max_team_size: int
    status: str
    created_by: int
    created_at: datetime
    updated_at: Optional[datetime] = None
    phases: list[HackathonPhaseRecord] = []
    participant_count: int = 0
    is_registered: bool = False


class HackathonListRecord(BaseModel):
    id: int
    name: str
    description: Optional[str] = None
    batch_id: Optional[int] = None
    start_date: datetime
    end_date: datetime
    status: str
    phase_count: int = 0
    participant_count: int = 0
    is_registered: bool = False


class HackathonListResponse(BaseModel):
    hackathons: list[HackathonListRecord]
    total: int
    page: int
    per_page: int
    total_pages: int


class HackathonRegistrationRecord(BaseModel):
    id: int
    hackathon_id: int
    user_id: int
    team_id: Optional[int] = None
    registered_at: datetime


class HackathonRegistrationPayload(BaseModel):
    team_id: Optional[int] = Field(default=None, description="Optional team to join with.")


class HackathonSubmissionRecord(BaseModel):
    id: int
    hackathon_id: int
    phase_id: int
    user_id: int
    team_id: Optional[int] = None
    submitted_at: datetime
    file_urls: Optional[list[str]] = None
    notes: Optional[str] = None
    score: Optional[float] = None
    evaluator_id: Optional[int] = None
    evaluated_at: Optional[datetime] = None


class HackathonLeaderboardEntry(BaseModel):
    rank: int
    user_id: int
    user_name: str
    username: str
    total_score: float
    submissions_count: int


class HackathonLeaderboardResponse(BaseModel):
    hackathon_id: int
    entries: list[HackathonLeaderboardEntry]


class HackathonPhaseAnalytics(BaseModel):
    phase_id: int
    phase_name: str
    total_registered: int
    total_submitted: int
    total_scored: int
    average_score: Optional[float] = None


class HackathonAnalyticsResponse(BaseModel):
    hackathon_id: int
    phases: list[HackathonPhaseAnalytics]


class HackathonLocationPayload(BaseModel):
    venue_name: str = Field(
        ..., description="Venue name.", json_schema_extra={"example": "Building 42, Conference Hall A"}
    )
    address: Optional[str] = Field(default=None, description="Full address.")
    longitude: float = Field(..., ge=-180, le=180, description="Longitude.")
    latitude: float = Field(..., ge=-90, le=90, description="Latitude.")


class HackathonLocationRecord(BaseModel):
    id: int
    hackathon_id: int
    venue_name: str
    address: Optional[str] = None
    longitude: float
    latitude: float


class HackathonSeriesPayload(BaseModel):
    name: str = Field(..., description="Series name.", json_schema_extra={"example": "Weekly Sprints"})
    description: Optional[str] = None
    batch_id: Optional[int] = Field(default=None, description="Optional batch association.")
    frequency: str = Field(
        default="custom",
        description="daily / weekly / monthly / custom. Use 'custom' with explicit dates via custom_dates.",
        pattern=r"^(daily|weekly|monthly|custom)$",
    )
    interval: int = Field(default=1, ge=1, description="Every N units (ignored when frequency=custom).")
    custom_dates: Optional[list[str]] = Field(
        default=None,
        description="Explicit ISO datetime strings for custom frequency. Ignored for regular frequencies.",
        json_schema_extra={"example": ["2026-08-01T09:00:00", "2026-08-05T09:00:00"]},
    )
    start_date: datetime = Field(..., description="First occurrence (for regular) or range start.")
    end_date: datetime = Field(..., description="Last occurrence (for regular) or range end.")
    duration_hours: int = Field(default=24, ge=1, description="Duration of each generated hackathon in hours.")
    max_team_size: int = Field(default=1, ge=1)


class HackathonSeriesRecord(BaseModel):
    id: int
    name: str
    description: Optional[str] = None
    batch_id: Optional[int] = None
    frequency: str
    interval: int
    custom_dates: Optional[list[str]] = None
    start_date: datetime
    end_date: datetime
    duration_hours: int
    max_team_size: int
    created_by: int
    created_at: datetime
    hackathons: list = []


class HackathonSeriesListRecord(BaseModel):
    id: int
    name: str
    description: Optional[str] = None
    batch_id: Optional[int] = None
    frequency: str
    interval: int
    start_date: datetime
    end_date: datetime
    hackathon_count: int = 0


class HackathonProjectPayload(BaseModel):
    project_path: str = Field(
        ...,
        description="GitLab project path (e.g. 'group/repo-name').",
        json_schema_extra={"example": "tools/internship-work-tracker"},
    )
    team_members: list[str] = Field(
        ...,
        description="GitLab usernames of team members. Must be project members.",
        json_schema_extra={"example": ["alice", "bob"]},
    )
    submission_id: Optional[int] = Field(default=None, description="Optional submission to link to.")


class HackathonProjectRecord(BaseModel):
    id: int
    hackathon_id: int
    submission_id: Optional[int] = None
    gitlab_project_id: int
    project_path: str
    team_members: list[str] = []
    created_at: datetime


class ContributorEntry(BaseModel):
    username: str
    commits: int = 0
    mrs: int = 0
    issues: int = 0
    raw_score: float = 0.0
    percentage: float = 0.0


class HackathonContributionsResponse(BaseModel):
    hackathon_id: int
    project_id: int
    project_path: str
    start_date: datetime
    end_date: datetime
    members: list[ContributorEntry]
