from typing import Optional

from pydantic import BaseModel, Field


class HackathonSubmissionRecord(BaseModel):
    id: int = Field(..., json_schema_extra={"example": 1})
    team_name: str = Field(..., json_schema_extra={"example": "Team Alpha"})
    submission_title: str = Field(..., json_schema_extra={"example": "Alpha App"})
    submission_link: str = Field(..., json_schema_extra={"example": "https://example.com/app"})
    submitted_at: Optional[str] = Field(default=None, json_schema_extra={"example": "2026-01-02"})
    innovation: int = Field(default=0, json_schema_extra={"example": 5})
    impact: int = Field(default=0, json_schema_extra={"example": 4})
    feasibility: int = Field(default=0, json_schema_extra={"example": 3})
    presentation: int = Field(default=0, json_schema_extra={"example": 2})
    total_score: int = Field(default=0, json_schema_extra={"example": 14})
    rank: int = Field(default=0, json_schema_extra={"example": 1})


class HackathonDetailResponse(BaseModel):
    id: int = Field(..., json_schema_extra={"example": 1})
    name: str = Field(..., json_schema_extra={"example": "Global Hack"})
    start_date: Optional[str] = Field(default=None, json_schema_extra={"example": "2026-01-01"})
    end_date: Optional[str] = Field(default=None, json_schema_extra={"example": "2026-01-05"})
    status: str = Field(default="draft", json_schema_extra={"example": "active"})
    submission_count: int = Field(default=0, json_schema_extra={"example": 2})
    submissions: list[HackathonSubmissionRecord] = Field(default_factory=list)
