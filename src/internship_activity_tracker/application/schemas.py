"""Pydantic schemas for supervisor evaluation responses."""

from typing import Optional

from pydantic import BaseModel, Field


class TrendSignal(BaseModel):
    direction: str = Field(..., description="improving, declining, or flat")
    magnitude: float = Field(..., description="Magnitude of the trend")
    current_value: Optional[float] = Field(None, description="Current week's value")
    rolling_average: Optional[float] = Field(None, description="Rolling average over previous weeks")


class EvaluationSignal(BaseModel):
    point_in_time_score: float = Field(..., description="Point-in-time score for the signal")
    trend: Optional[TrendSignal] = Field(None, description="Optional week-over-week trend signal")


class SupervisorEvaluationResponse(BaseModel):
    performs_dependably: EvaluationSignal
    learns_quickly: EvaluationSignal
    demonstrates_organizational_skills: EvaluationSignal
    is_self_reliant: EvaluationSignal
    uses_time_effectively: EvaluationSignal
