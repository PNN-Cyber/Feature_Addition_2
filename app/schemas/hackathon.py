"""
Pydantic schemas for hackathon phase and submission tracking (Issue #32).
"""

from typing import List, Optional

from pydantic import BaseModel, ConfigDict, Field

# ── Hackathon Phase ───────────────────────────────────────────────────────────


class HackathonPhaseCreate(BaseModel):
    name: str = Field(..., description="Name of the hackathon phase.", json_schema_extra={"example": "Ideation"})
    start_date: str = Field(..., description="Start date (YYYY-MM-DD).", json_schema_extra={"example": "2025-07-01"})
    end_date: str = Field(..., description="End date (YYYY-MM-DD).", json_schema_extra={"example": "2025-07-05"})
    order_index: int = Field(default=0, description="Chronological ordering index.", json_schema_extra={"example": 1})


class HackathonPhaseUpdate(BaseModel):
    name: Optional[str] = Field(default=None, json_schema_extra={"example": "Prototype"})
    start_date: Optional[str] = Field(default=None, json_schema_extra={"example": "2025-07-06"})
    end_date: Optional[str] = Field(default=None, json_schema_extra={"example": "2025-07-10"})
    order_index: Optional[int] = Field(default=None, json_schema_extra={"example": 2})


class HackathonPhaseRecord(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int = Field(..., json_schema_extra={"example": 1})
    hackathon_id: int = Field(..., json_schema_extra={"example": 1})
    name: str = Field(..., json_schema_extra={"example": "Ideation"})
    start_date: str = Field(..., json_schema_extra={"example": "2025-07-01"})
    end_date: str = Field(..., json_schema_extra={"example": "2025-07-05"})
    order_index: int = Field(default=0, json_schema_extra={"example": 1})


# ── Hackathon ─────────────────────────────────────────────────────────────────


class HackathonCreate(BaseModel):
    name: str = Field(
        ..., description="Name of the hackathon.", json_schema_extra={"example": "Swecha Summer Hackathon 2025"}
    )
    batch_id: Optional[int] = Field(default=None, description="Optional batch ID.", json_schema_extra={"example": 1})
    start_date: Optional[str] = Field(
        default=None, description="Start date.", json_schema_extra={"example": "2025-07-01"}
    )
    end_date: Optional[str] = Field(default=None, description="End date.", json_schema_extra={"example": "2025-07-15"})
    phases: List[HackathonPhaseCreate] = Field(default_factory=list, description="Initial phases to create.")


class HackathonUpdate(BaseModel):
    name: Optional[str] = Field(default=None, json_schema_extra={"example": "Swecha Summer Hackathon 2025"})
    batch_id: Optional[int] = Field(default=None, json_schema_extra={"example": 1})
    start_date: Optional[str] = Field(default=None, json_schema_extra={"example": "2025-07-01"})
    end_date: Optional[str] = Field(default=None, json_schema_extra={"example": "2025-07-15"})


class HackathonRecord(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int = Field(..., json_schema_extra={"example": 1})
    name: str = Field(..., json_schema_extra={"example": "Swecha Summer Hackathon 2025"})
    batch_id: Optional[int] = Field(default=None, json_schema_extra={"example": 1})
    start_date: Optional[str] = Field(default=None, json_schema_extra={"example": "2025-07-01"})
    end_date: Optional[str] = Field(default=None, json_schema_extra={"example": "2025-07-15"})
    phases: List[HackathonPhaseRecord] = Field(default_factory=list)


class HackathonListResponse(BaseModel):
    hackathons: List[HackathonRecord]


# ── Hackathon Submission ──────────────────────────────────────────────────────


class HackathonSubmissionCreate(BaseModel):
    phase_id: int = Field(..., description="ID of the phase being submitted to.", json_schema_extra={"example": 1})
    project_title: str = Field(
        ..., description="Title of the project or submission.", json_schema_extra={"example": "AI Attendance Tracker"}
    )
    submission_url: Optional[str] = Field(
        default=None,
        description="Link to repo or demo.",
        json_schema_extra={"example": "https://code.swecha.org/team/project"},
    )
    team_id: Optional[int] = Field(default=None, description="Optional team ID.", json_schema_extra={"example": 5})
    status: str = Field(
        default="pending review",
        description="Status: accepted, rejected, or pending review.",
        json_schema_extra={"example": "pending review"},
    )


class HackathonSubmissionUpdate(BaseModel):
    project_title: Optional[str] = Field(default=None, json_schema_extra={"example": "AI Attendance Tracker"})
    submission_url: Optional[str] = Field(
        default=None, json_schema_extra={"example": "https://code.swecha.org/team/project"}
    )
    status: Optional[str] = Field(
        default=None,
        description="Status: accepted, rejected, or pending review.",
        json_schema_extra={"example": "accepted"},
    )


class HackathonSubmissionRecord(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int = Field(..., json_schema_extra={"example": 1})
    hackathon_id: int = Field(..., json_schema_extra={"example": 1})
    phase_id: int = Field(..., json_schema_extra={"example": 1})
    user_id: int = Field(..., json_schema_extra={"example": 12})
    team_id: Optional[int] = Field(default=None, json_schema_extra={"example": 5})
    project_title: str = Field(..., json_schema_extra={"example": "AI Attendance Tracker"})
    submission_url: Optional[str] = Field(
        default=None, json_schema_extra={"example": "https://code.swecha.org/team/project"}
    )
    status: str = Field(..., json_schema_extra={"example": "accepted"})
    submitted_at: str = Field(..., json_schema_extra={"example": "2025-07-03T14:30:00Z"})


class HackathonSubmissionListResponse(BaseModel):
    submissions: List[HackathonSubmissionRecord]


# ── Analytics & Visualization Fallbacks ───────────────────────────────────────


class PhaseSubmissionCountRecord(BaseModel):
    phase_id: int = Field(..., json_schema_extra={"example": 1})
    phase_name: str = Field(..., json_schema_extra={"example": "Ideation"})
    start_date: str = Field(..., json_schema_extra={"example": "2025-07-01"})
    end_date: str = Field(..., json_schema_extra={"example": "2025-07-05"})
    total_submissions: int = Field(default=0, json_schema_extra={"example": 15})
    accepted: int = Field(default=0, json_schema_extra={"example": 10})
    rejected: int = Field(default=0, json_schema_extra={"example": 2})
    pending_review: int = Field(default=0, json_schema_extra={"example": 3})


class ChartSeries(BaseModel):
    name: str = Field(..., json_schema_extra={"example": "Accepted"})
    data: List[int] = Field(..., json_schema_extra={"example": [10, 8, 5]})


class HackathonChartData(BaseModel):
    categories: List[str] = Field(
        ..., description="Phase names for x-axis.", json_schema_extra={"example": ["Ideation", "Prototype", "Final"]}
    )
    series: List[ChartSeries] = Field(..., description="Datasets for stacked bar chart.")


class HackathonAnalyticsResponse(BaseModel):
    hackathon_id: int = Field(..., json_schema_extra={"example": 1})
    hackathon_name: str = Field(..., json_schema_extra={"example": "Swecha Summer Hackathon 2025"})
    phases: List[PhaseSubmissionCountRecord]
    chart_data: HackathonChartData
    table_data: List[PhaseSubmissionCountRecord]
