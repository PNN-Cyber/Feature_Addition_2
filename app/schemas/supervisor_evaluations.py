from pydantic import BaseModel, Field, field_validator

RATING_VALUES = {"needs_improvement", "satisfactory", "good", "excellent"}
PARAMETER_KEYS = (
    "dependability",
    "cooperation",
    "interest_in_work",
    "learns_quickly",
    "initiative",
    "quality_of_work",
    "accepts_responsibility",
    "accepts_criticism",
    "organizational_skills",
    "technical_knowledge",
    "good_judgment",
    "creativity",
    "problem_analysis",
    "self_reliance",
    "oral_communication",
    "written_communication",
    "professional_attitude",
    "professional_appearance",
    "punctuality",
    "time_management",
    "demonstrates_organizational_skills",
)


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
        description="All 21 behavioral parameter ratings.",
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
    parameter_labels: dict[str, str] = Field(default_factory=dict)
    supporting_signals: dict[str, list[str]] = Field(default_factory=dict)
    score: float = 0.0
    evaluated_at: str = ""


class SupervisorEvaluationListResponse(BaseModel):
    evaluations: list[SupervisorEvaluationRecord] = Field(default_factory=list)
