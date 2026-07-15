from __future__ import annotations

from datetime import date

from pydantic import BaseModel, Field


class HackathonPhaseSubmissionCounts(BaseModel):
    phase_id: int
    phase_name: str
    start_date: date
    end_date: date
    total_submissions: int = Field(ge=0)
    accepted: int = Field(ge=0)
    rejected: int = Field(ge=0)
    pending: int = Field(ge=0)


class HackathonPhaseSubmissionCountsResponse(BaseModel):
    hackathon_id: int
    hackathon_name: str
    phases: list[HackathonPhaseSubmissionCounts]
