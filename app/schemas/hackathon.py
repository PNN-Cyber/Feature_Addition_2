from __future__ import annotations

from pydantic import BaseModel


class EvaluationScores(BaseModel):
    innovation: int
    impact: int
    feasibility: int
    presentation: int


class Submission(BaseModel):
    id: str
    team_name: str
    title: str
    link: str
    submitted_at: str
    scores: EvaluationScores
    total: int


class HackathonSummary(BaseModel):
    id: str
    name: str
    start_date: str
    end_date: str
    status: str


class SubmissionsListResponse(BaseModel):
    submissions: list[Submission]
