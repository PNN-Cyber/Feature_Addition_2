"""
Pydantic schemas for the /api/supervisor-evaluation router.

Supported rating scale (4-point):
    needs_improvement | satisfactory | good | excellent

Supported parameters:
    shows_interest_in_work  — Shows interest in work
"""

from typing import Annotated, Literal, Optional

from pydantic import BaseModel, Field

# ── Rating scale ───────────────────────────────────────────────────────────────

EvaluationRating = Literal["needs_improvement", "satisfactory", "good", "excellent"]

RATING_LABELS: dict[str, str] = {
    "needs_improvement": "Needs Improvement",
    "satisfactory": "Satisfactory",
    "good": "Good",
    "excellent": "Excellent",
}

# ── Parameters ─────────────────────────────────────────────────────────────────

EvaluationParameter = Literal["shows_interest_in_work"]

PARAMETER_LABELS: dict[str, str] = {
    "shows_interest_in_work": "Shows interest in work",
}

VALID_PARAMETERS: list[str] = list(PARAMETER_LABELS.keys())


# ── Supporting signals (read-only) ─────────────────────────────────────────────


class InterestSignals(BaseModel):
    """Read-only engagement signals surfaced beside the rating field."""

    standup_days_submitted: int = Field(
        default=0,
        description="Number of days the intern submitted a standup in the period.",
        json_schema_extra={"example": 4},
    )
    standup_total_days: int = Field(
        default=0,
        description="Total working days in the evaluated period.",
        json_schema_extra={"example": 5},
    )
    corpus_media_uploads: int = Field(
        default=0,
        description="Number of voluntary media/file uploads the intern made on Corpus.",
        json_schema_extra={"example": 2},
    )
    extra_issues_completed: int = Field(
        default=0,
        description="Issues completed beyond the assigned/required count.",
        json_schema_extra={"example": 1},
    )
    profile_readme_compliant: bool = Field(
        default=False,
        description="Whether the intern's GitLab profile README meets compliance requirements.",
        json_schema_extra={"example": True},
    )


# ── Parameter descriptor (for /parameters endpoint) ──────────────────────────


class EvaluationParameterInfo(BaseModel):
    parameter: str = Field(..., json_schema_extra={"example": "shows_interest_in_work"})
    label: str = Field(..., json_schema_extra={"example": "Shows interest in work"})
    rating_options: list[str] = Field(
        default_factory=lambda: list(RATING_LABELS.keys()),
        json_schema_extra={"example": ["needs_improvement", "satisfactory", "good", "excellent"]},
    )


class EvaluationParametersResponse(BaseModel):
    parameters: list[EvaluationParameterInfo]


# ── Submit (mentor → write) ────────────────────────────────────────────────────


class SupervisorEvaluationCreate(BaseModel):
    intern_id: int = Field(..., description="ID of the intern being evaluated.", json_schema_extra={"example": 12})
    # pyrefly: ignore [no-matching-overload]
    parameter: Annotated[str, Field(..., description="Evaluation parameter key.")] = Field(
        ..., json_schema_extra={"example": "shows_interest_in_work"}
    )
    # pyrefly: ignore [no-matching-overload]
    rating: EvaluationRating = Field(..., description="4-point rating.", json_schema_extra={"example": "good"})
    notes: Optional[str] = Field(
        default=None,
        max_length=500,
        description="Optional free-text notes from the mentor.",
        json_schema_extra={"example": "Consistently shows curiosity in code reviews."},
    )


# ── Response (all roles → read) ────────────────────────────────────────────────


class SupervisorEvaluationRecord(BaseModel):
    id: int = Field(..., json_schema_extra={"example": 1})
    intern_id: int = Field(..., json_schema_extra={"example": 12})
    mentor_id: int = Field(..., json_schema_extra={"example": 3})
    parameter: str = Field(..., json_schema_extra={"example": "shows_interest_in_work"})
    parameter_label: str = Field(..., json_schema_extra={"example": "Shows interest in work"})
    rating: str = Field(..., json_schema_extra={"example": "good"})
    rating_label: str = Field(..., json_schema_extra={"example": "Good"})
    notes: Optional[str] = Field(default=None, json_schema_extra={"example": "Shows curiosity."})
    signals: Optional[InterestSignals] = Field(
        default=None,
        description="Supporting read-only engagement signals (populated when available).",
    )
    created_at: str = Field(..., json_schema_extra={"example": "2026-10-27T10:00:00"})
    updated_at: str = Field(..., json_schema_extra={"example": "2026-10-27T12:00:00"})


class SupervisorEvaluationListResponse(BaseModel):
    intern_id: int = Field(..., json_schema_extra={"example": 12})
    evaluations: list[SupervisorEvaluationRecord] = Field(default_factory=list)
