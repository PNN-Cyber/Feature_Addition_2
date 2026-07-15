from __future__ import annotations

from typing import List, Optional

from pydantic import BaseModel, Field

VALID_RATINGS = {"needs_improvement", "satisfactory", "good", "excellent"}
VALID_PARAMETERS = {"analyzes_problems_effectively"}
PARAMETER_LABELS = {"analyzes_problems_effectively": "Analyzes problems effectively"}


class RatingInput(BaseModel):
    parameter_key: str = Field(..., description="The key of the rubric parameter (e.g. analyzes_problems_effectively)")
    rating: str = Field(..., description="The rating: needs_improvement, satisfactory, good, excellent")


class EvaluationCreateUpdatePayload(BaseModel):
    user_id: int = Field(..., description="The user ID of the intern being evaluated")
    overall_performance: Optional[str] = Field(None, description="Optional overall performance summary rating")
    additional_comments: Optional[str] = Field(None, description="Optional text feedback/comments")
    ratings: List[RatingInput] = Field(..., description="The parameter ratings list")


class RatingResponse(BaseModel):
    parameter_key: str
    parameter_label: str
    rating: str


class EvaluationResponse(BaseModel):
    id: int
    user_id: int
    evaluated_by: int
    overall_performance: Optional[str]
    additional_comments: Optional[str]
    evaluated_at: str
    ratings: List[RatingResponse]
