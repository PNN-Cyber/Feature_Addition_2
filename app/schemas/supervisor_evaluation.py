"""Schemas for supervisor evaluations."""

from datetime import datetime
from typing import Literal

from pydantic import BaseModel, Field

SupervisorRating = Literal["needs_improvement", "satisfactory", "good", "excellent"]
SupervisorParameterKey = Literal["shows_initiative"]


class SupervisorEvaluationRatingInput(BaseModel):
    parameter_key: SupervisorParameterKey
    rating: SupervisorRating


class SupervisorEvaluationPayload(BaseModel):
    overall_performance: SupervisorRating | None = None
    additional_comments: str | None = None
    ratings: list[SupervisorEvaluationRatingInput] = Field(min_length=1)


class SupervisorEvaluationRatingRecord(BaseModel):
    parameter_key: SupervisorParameterKey
    parameter_label: str
    rating: SupervisorRating


class SupervisorEvaluationResponse(BaseModel):
    id: int
    user_id: int
    evaluated_by: int
    overall_performance: SupervisorRating | None = None
    additional_comments: str | None = None
    evaluated_at: datetime
    ratings: list[SupervisorEvaluationRatingRecord]
