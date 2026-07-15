from datetime import datetime
from typing import Optional

from pydantic import BaseModel, Field


class HackathonPayload(BaseModel):
    name: str = Field(..., description="Hackathon name.", json_schema_extra={"example": "Summer Hackathon 2026"})
    description: Optional[str] = Field(default=None, description="Description of the hackathon.")
    start_date: datetime = Field(..., description="Start date/time.")
    end_date: datetime = Field(..., description="End date/time.")
    max_team_size: int = Field(default=1, ge=1, description="Maximum participants per team.")


class HackathonUpdatePayload(BaseModel):
    name: Optional[str] = None
    description: Optional[str] = None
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


class HackathonPhaseRecord(BaseModel):
    id: int
    hackathon_id: int
    name: str
    description: Optional[str] = None
    order: int
    submission_deadline: datetime
    max_score: float


class HackathonRecord(BaseModel):
    id: int
    name: str
    description: Optional[str] = None
    start_date: datetime
    end_date: datetime
    max_team_size: int
    status: str
    created_by: int
    created_at: datetime
    updated_at: Optional[datetime] = None
    phases: list[HackathonPhaseRecord] = []
    participant_count: int = 0


class HackathonListRecord(BaseModel):
    id: int
    name: str
    description: Optional[str] = None
    start_date: datetime
    end_date: datetime
    status: str
    phase_count: int = 0
    participant_count: int = 0
    is_registered: bool = False


class HackathonListResponse(BaseModel):
    hackathons: list[HackathonListRecord]
    total: int


class HackathonRegistrationRecord(BaseModel):
    id: int
    hackathon_id: int
    user_id: int
    team_id: Optional[int] = None
    registered_at: datetime


class HackathonSubmissionPayload(BaseModel):
    file_urls: Optional[list[str]] = Field(default=None, description="URLs to submitted files.")
    notes: Optional[str] = None


class HackathonScorePayload(BaseModel):
    score: float = Field(..., gt=0, description="Score awarded for this submission.")
    notes: Optional[str] = None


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
