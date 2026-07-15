from typing import Optional

from pydantic import BaseModel, Field


class SkillRatingInput(BaseModel):
    skill_name: str = Field(
        ...,
        max_length=100,
        description="Skill name — matched against the skills vocabulary where possible.",
        json_schema_extra={"example": "Python"},
    )
    proficiency: str = Field(
        ...,
        description="Self-rated level: beginner, intermediate, advanced, or expert.",
        json_schema_extra={"example": "beginner"},
    )


class SkillAssessmentPayload(BaseModel):
    phase: str = Field(
        ...,
        description="Which bookend this assessment is for: 'baseline' or 'final'.",
        json_schema_extra={"example": "baseline"},
    )
    ratings: list[SkillRatingInput] = Field(
        ...,
        description="One rating per skill. At least one is required.",
        json_schema_extra={"example": [{"skill_name": "Python", "proficiency": "beginner"}]},
    )
    user_id: Optional[int] = Field(
        default=None,
        description="Admin only: submit this assessment on behalf of the given intern. Defaults to yourself.",
        json_schema_extra={"example": 12},
    )


class SkillAssessmentRecord(BaseModel):
    id: int = Field(..., json_schema_extra={"example": 1})
    user_id: int = Field(..., json_schema_extra={"example": 12})
    skill_name: str = Field(..., json_schema_extra={"example": "Python"})
    proficiency: str = Field(..., json_schema_extra={"example": "beginner"})
    phase: str = Field(..., json_schema_extra={"example": "baseline"})
    assessed_at: str = Field(default="", json_schema_extra={"example": "2025-06-02T10:00:00"})


class SkillAssessmentListResponse(BaseModel):
    assessments: list[SkillAssessmentRecord] = Field(default_factory=list)


class SkillGrowthEntry(BaseModel):
    skill_name: str = Field(..., json_schema_extra={"example": "Python"})
    baseline: Optional[str] = Field(default=None, json_schema_extra={"example": "beginner"})
    final: Optional[str] = Field(default=None, json_schema_extra={"example": "advanced"})
    delta: Optional[int] = Field(
        default=None,
        description="Level steps gained (positive) or lost (negative); null when only one phase exists.",
        json_schema_extra={"example": 2},
    )
    status: str = Field(
        ...,
        description="improved / unchanged / declined / newly_added / baseline_only.",
        json_schema_extra={"example": "improved"},
    )


class SkillGrowthSummary(BaseModel):
    improved: int = Field(default=0, json_schema_extra={"example": 3})
    unchanged: int = Field(default=0, json_schema_extra={"example": 1})
    declined: int = Field(default=0, json_schema_extra={"example": 0})
    newly_added: int = Field(default=0, json_schema_extra={"example": 2})
    baseline_only: int = Field(default=0, json_schema_extra={"example": 0})
    total_skills: int = Field(default=0, json_schema_extra={"example": 6})


class SkillGrowthResponse(BaseModel):
    user_id: int = Field(..., json_schema_extra={"example": 12})
    has_baseline: bool = Field(default=False, json_schema_extra={"example": True})
    has_final: bool = Field(default=False, json_schema_extra={"example": True})
    skills: list[SkillGrowthEntry] = Field(default_factory=list)
    summary: SkillGrowthSummary = Field(default_factory=SkillGrowthSummary)
