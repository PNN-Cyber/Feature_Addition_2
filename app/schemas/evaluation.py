"""
Pydantic schemas for the Supervisor Evaluation API (Issue #72).
"""

from __future__ import annotations

from pydantic import BaseModel, field_validator

from internship_activity_tracker.application.evaluation_constants import VALID_PARAMETER_KEYS, VALID_RATINGS

# ── Request schemas ───────────────────────────────────────────────────────────


class EvaluationRatingInput(BaseModel):
    """A single parameter rating submitted by a mentor."""

    parameter_key: str
    rating: str

    @field_validator("parameter_key")
    @classmethod
    def validate_parameter_key(cls, v: str) -> str:
        if v not in VALID_PARAMETER_KEYS:
            valid = ", ".join(sorted(VALID_PARAMETER_KEYS))
            raise ValueError(f"Invalid parameter_key '{v}'. Valid values: {valid}.")
        return v

    @field_validator("rating")
    @classmethod
    def validate_rating(cls, v: str) -> str:
        if v not in VALID_RATINGS:
            valid = ", ".join(sorted(VALID_RATINGS))
            raise ValueError(f"Invalid rating '{v}'. Valid values: {valid}.")
        return v

    model_config = {"json_schema_extra": {"example": {"parameter_key": "shows_initiative", "rating": "good"}}}


class SubmitEvaluationRequest(BaseModel):
    """Request body for submitting or updating a mentor evaluation."""

    intern_id: int
    batch_id: int
    ratings: list[EvaluationRatingInput]

    model_config = {
        "json_schema_extra": {
            "example": {
                "intern_id": 42,
                "batch_id": 1,
                "ratings": [{"parameter_key": "shows_initiative", "rating": "good"}],
            }
        }
    }


# ── Response schemas ──────────────────────────────────────────────────────────


class EvaluationRatingResponse(BaseModel):
    """A single parameter rating in an evaluation response."""

    parameter_key: str
    label: str
    description: str
    rating: str


class EvaluationResponse(BaseModel):
    """Full evaluation response including all rated parameters."""

    id: int
    intern_id: int
    mentor_id: int
    batch_id: int
    submitted_at: str | None
    ratings: list[EvaluationRatingResponse]


class ParameterInfo(BaseModel):
    """Metadata about a single evaluation parameter."""

    parameter_key: str
    label: str
    description: str


class SignalSource(BaseModel):
    """Advisory signal data from a single external source."""

    description: str
    signals: list[str] | None


class SupportingSignalsResponse(BaseModel):
    """Read-only advisory signals to help the mentor assess an intern."""

    intern_id: int
    corpus: SignalSource
    gitlab: SignalSource
    learning: SignalSource
    trends: SignalSource

