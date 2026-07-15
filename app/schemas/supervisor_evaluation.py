"""Pydantic schemas for the supervisor evaluation endpoints (issue #66)."""

from typing import Any, Optional

from pydantic import BaseModel, Field, field_validator

# ── constants (mirror models.py — kept in sync) ────────────────────────────────

VALID_PARAMETER_KEYS = [
    "performs_dependably",
    # Future evaluation parameters go here
]

VALID_RATING_VALUES = ["needs_improvement", "satisfactory", "good", "excellent"]

# ── request / response schemas ────────────────────────────────────────────────


class SupervisorRatingUpsertRequest(BaseModel):
    """Payload for creating or updating a supervisor evaluation rating."""

    parameter_key: str = Field(
        ...,
        description=(
            f"Evaluation parameter to rate.  Must be one of the known parameter keys: {VALID_PARAMETER_KEYS}."
        ),
        json_schema_extra={"example": "performs_dependably"},
    )
    rating: str = Field(
        ...,
        description=(f"4-point rating scale value.  Must be one of: {VALID_RATING_VALUES}."),
        json_schema_extra={"example": "good"},
    )
    notes: Optional[str] = Field(
        default=None,
        max_length=2000,
        description="Optional qualitative notes from the evaluating mentor.",
        json_schema_extra={"example": "Consistently submits standups and closes issues on schedule."},
    )

    @field_validator("parameter_key")
    @classmethod
    def validate_parameter_key(cls, value: str) -> str:
        """Reject unknown evaluation parameter keys at the application layer."""
        if value not in VALID_PARAMETER_KEYS:
            raise ValueError(f"Invalid parameter_key '{value}'.  Allowed values: {VALID_PARAMETER_KEYS}")
        return value

    @field_validator("rating")
    @classmethod
    def validate_rating(cls, value: str) -> str:
        """Reject invalid rating values at the application layer."""
        if value not in VALID_RATING_VALUES:
            raise ValueError(f"Invalid rating '{value}'.  Allowed values: {VALID_RATING_VALUES}")
        return value


class SupervisorRatingRecord(BaseModel):
    """A stored supervisor evaluation rating (returned to callers)."""

    id: int
    intern_id: int
    evaluator_id: int
    parameter_key: str
    parameter_label: str = Field(
        description="Human-readable label for the parameter key.",
    )
    rating: str
    notes: Optional[str] = None
    created_at: str
    updated_at: str


class SupervisorRatingResponse(BaseModel):
    """Response returned after a successful upsert."""

    message: str
    rating: SupervisorRatingRecord


class SupervisorRatingSummary(BaseModel):
    """Summary view of an intern's evaluation rating for read-only consumers."""

    parameter_key: str
    parameter_label: str
    rating: str
    notes: Optional[str] = None


class PerformsDependablySignalsResponse(BaseModel):
    """
    Read-only data signals for the ``performs_dependably`` evaluation parameter.

    These signals are strictly informational — they MUST NOT be used to
    auto-calculate or auto-set any rating.  They surface platform data to help
    the mentor make an informed judgment.
    """

    parameter_key: str
    parameter_label: str
    read_only: bool = True
    standup: dict[str, Any] = Field(description="Standup completion signals from corpus.swecha.org.")
    leave_and_visits: dict[str, Any] = Field(
        description="Leave/absence ratio and faculty site-visit flags from corpus.swecha.org (HR/Admin)."
    )
    gitlab: dict[str, Any] = Field(
        description=(
            "Commit frequency consistency, pipeline success rate, and on-time "
            "issue/MR closure rates from code.swecha.org."
        )
    )
    learning: dict[str, Any] = Field(
        description="Course/module completion pace and on-time assignment submissions from learning.swecha.org."
    )
