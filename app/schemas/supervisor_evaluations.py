from pydantic import BaseModel, Field, field_validator

from internship_activity_tracker.application.supervisor_evaluation_parameters import (
    RATING_SCALE,
    SUPERVISOR_EVALUATION_PARAMETERS,
)

RATING_VALUES = set(RATING_SCALE)
PARAMETER_KEYS = SUPERVISOR_EVALUATION_PARAMETERS


class SupervisorEvaluationPayload(BaseModel):
    user_id: int = Field(..., description="Intern user ID.", json_schema_extra={"example": 12})
    overall_performance: str | None = Field(
        default=None,
        description="Overall performance rating.",
        json_schema_extra={"example": "good"},
    )
    additional_comments: str | None = Field(default=None, description="Optional evaluator comments.")
    ratings: dict[str, str] = Field(
        ...,
        description="All 20 behavioral parameter ratings.",
        examples=[dict.fromkeys(PARAMETER_KEYS, "good")],
    )

    @field_validator("overall_performance")
    @classmethod
    def validate_overall(cls, value: str | None) -> str | None:
        if value is None:
            return None
        rating = value.strip().lower()
        if rating not in RATING_VALUES:
            raise ValueError("overall_performance must be needs_improvement, satisfactory, good, or excellent")
        return rating

    @field_validator("ratings")
    @classmethod
    def validate_ratings(cls, value: dict[str, str]) -> dict[str, str]:
        required = set(PARAMETER_KEYS)
        received = set(value)
        missing = sorted(required - received)
        unknown = sorted(received - required)
        if missing:
            raise ValueError(f"Missing supervisor evaluation parameters: {', '.join(missing)}")
        if unknown:
            raise ValueError(f"Unknown supervisor evaluation parameters: {', '.join(unknown)}")
        normalized = {}
        for key, raw_rating in value.items():
            rating = raw_rating.strip().lower()
            if rating not in RATING_VALUES:
                raise ValueError(f"{key} must be needs_improvement, satisfactory, good, or excellent")
            normalized[key] = rating
        return normalized


class SupervisorEvaluationRecord(BaseModel):
    id: int
    user_id: int
    intern_name: str = ""
    intern_username: str = ""
    batch_id: int | None = None
    batch_name: str = ""
    evaluated_by: int
    evaluator_name: str = ""
    evaluator_username: str = ""
    overall_performance: str = ""
    additional_comments: str = ""
    ratings: dict[str, str] = Field(default_factory=dict)
    score: float = 0.0
    evaluated_at: str = ""


class SupervisorEvaluationListResponse(BaseModel):
    evaluations: list[SupervisorEvaluationRecord] = Field(default_factory=list)


class SupervisorEvaluationDataSignal(BaseModel):
    """A read-only supporting signal surfaced next to a rating field."""

    source: str = Field(
        ..., description="Platform the signal is drawn from.", json_schema_extra={"example": "code.swecha.org"}
    )
    description: str = Field(..., description="What the signal captures.")
    available: bool = Field(
        ...,
        description="False when the signal depends on an integration that hasn't landed yet.",
        json_schema_extra={"example": True},
    )


class SupervisorEvaluationParameterMetadata(BaseModel):
    """Display metadata for one rubric parameter (label + supporting signals)."""

    key: str = Field(..., json_schema_extra={"example": "analyzes_problems_effectively"})
    label: str = Field(..., json_schema_extra={"example": "Analyzes problems effectively"})
    description: str = Field(
        default="", json_schema_extra={"example": "Breaks down and reasons through complex or unclear problems."}
    )
    data_signals: list[SupervisorEvaluationDataSignal] = Field(default_factory=list)


class SupervisorEvaluationRubricResponse(BaseModel):
    """The full rubric: the shared rating scale plus every parameter's metadata."""

    rating_scale: list[str] = Field(
        default_factory=list,
        description="Ordered 4-point scale, worst to best.",
        json_schema_extra={"example": ["needs_improvement", "satisfactory", "good", "excellent"]},
    )
    parameters: list[SupervisorEvaluationParameterMetadata] = Field(default_factory=list)
