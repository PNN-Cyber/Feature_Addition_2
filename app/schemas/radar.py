from typing import Dict, List, Optional

from pydantic import BaseModel, Field


class RadarAxisValue(BaseModel):
    """Single axis value for a radar chart dimension."""

    axis: str = Field(..., description="Name of the axis/dimension", example="Commits")
    value: float = Field(..., description="Normalized value (0-100 scale)", example=75.0)
    raw_value: float = Field(..., description="Original raw count/value", example=150)
    max_value: float = Field(..., description="Maximum value observed across all interns for normalization", example=200)


class GitLabRadarData(BaseModel):
    """Radar chart data for code.swecha.org (GitLab) contributions."""

    username: str = Field(..., description="GitLab username", example="alice_gl")
    display_name: str = Field(..., description="Display name", example="Alice")
    axes: List[RadarAxisValue] = Field(
        ...,
        description="Radar chart axes with normalized and raw values",
        example=[
            {"axis": "Commits", "value": 75.0, "raw_value": 150, "max_value": 200},
            {"axis": "MRs Opened", "value": 60.0, "raw_value": 12, "max_value": 20},
            {"axis": "MRs Merged", "value": 80.0, "raw_value": 8, "max_value": 10},
            {"axis": "Issues Opened", "value": 50.0, "raw_value": 5, "max_value": 10},
            {"axis": "Issues Closed", "value": 70.0, "raw_value": 7, "max_value": 10},
            {"axis": "Code Review Comments", "value": 40.0, "raw_value": 20, "max_value": 50},
        ],
    )
    date_range: Dict[str, Optional[str]] = Field(
        default_factory=dict,
        description="Date range for the data",
        example={"since": "2025-06-01", "until": "2025-06-30"},
    )


class CorpusRadarData(BaseModel):
    """Radar chart data for corpus.swecha.org contributions."""

    corpus_username: str = Field(..., description="Corpus username", example="alice123")
    display_name: str = Field(..., description="Display name", example="Alice")
    axes: List[RadarAxisValue] = Field(
        ...,
        description="Radar chart axes with normalized and raw values",
        example=[
            {"axis": "Audio Recordings Submitted", "value": 80.0, "raw_value": 40, "max_value": 50},
            {"axis": "Recordings Validated", "value": 60.0, "raw_value": 30, "max_value": 50},
            {"axis": "Hours Contributed", "value": 70.0, "raw_value": 35, "max_value": 50},
            {"axis": "Languages Covered", "value": 40.0, "raw_value": 4, "max_value": 10},
        ],
    )
    date_range: Dict[str, Optional[str]] = Field(
        default_factory=dict,
        description="Date range for the data",
        example={"since": "2025-06-01", "until": "2025-06-30"},
    )


class RadarChartResponse(BaseModel):
    """Combined response for both radar charts for a single intern."""

    gitlab: Optional[GitLabRadarData] = Field(default=None, description="GitLab radar chart data")
    corpus: Optional[CorpusRadarData] = Field(default=None, description="Corpus radar chart data")


class BatchRadarRequest(BaseModel):
    """Request for batch radar chart data (mentor/admin only)."""

    usernames: List[str] = Field(..., description="List of GitLab usernames", example=["alice_gl", "bob_gl"])
    corpus_usernames: Optional[List[str]] = Field(
        default=None, description="Optional list of Corpus usernames mapped to GitLab usernames by position"
    )
    since: Optional[str] = Field(default=None, description="Start date (YYYY-MM-DD)", example="2025-06-01")
    until: Optional[str] = Field(default=None, description="End date (YYYY-MM-DD)", example="2025-06-30")
    project_ids: Optional[str] = Field(default=None, description="Comma-separated GitLab project IDs", example="101,202")


class BatchRadarResponse(BaseModel):
    """Response for batch radar chart data."""

    interns: List[RadarChartResponse] = Field(..., description="Radar chart data for each intern")
