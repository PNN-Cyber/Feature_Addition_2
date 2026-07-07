from datetime import datetime
from typing import Optional

# pyrefly: ignore [unused-import]
from pydantic import BaseModel, Field

VALID_PROFICIENCIES = {"beginner", "intermediate", "advanced", "experts"}
VALID_PHASES = {"baseline", "final"}


class SkillAssessmentPayload(BaseModel):
    skill_name: str = Field(
        ...,
        max_length=100,
        description="Name of the skill (matched against #50's skills vocabulary where possible).",
        json_schema_extra={"example": "Python"},
    )
    proficiency: str = Field(
        ...,
        pattern="^(beginner|intermediate|advanced|expert)$",
        description="Self-rated proficiency level.",
        json_schema_extra={"example": "intermediate"},
    )


class SkillAssessmentBulkPayload(BaseModel):
    assessments: list[SkillAssessmentPayload] = Field(
        ...,
        min_length=1,
        description="One or more skill assessments to submit for this phase.",
    )


class SkillAssessmentRecord(BaseModel):
    id: int = Field(..., json_schema_extra={"example": 1})
    user_id: int = Field(..., json_schema_extra={"example": 12})
    skill_name: str = Field(..., json_schema_extra={"example": "Python"})
    proficiency: str = Field(..., json_schema_extra={"example": "intermediate"})
    phase: str = Field(..., json_schema_extra={"example": "baseline"})
    assessed_at: datetime = Field(..., json_schema_extra={"example": "2026-07-01T10:00:00"})


class SkillDelta(BaseModel):
    skill_name: str = Field(..., json_schema_extra={"example": "Python"})
    baseline: Optional[str] = Field(default=None, json_schema_extra={"example": "beginner"})
    final: Optional[str] = Field(default=None, json_schema_extra={"example": "advanced"})
    delta: Optional[int] = Field(default=None, json_schema_extra={"example": 2})


class SkillGrowthSummary(BaseModel):
    improved: int = Field(0, json_schema_extra={"example": 3})
    unchanged: int = Field(0, json_schema_extra={"example": 1})
    newly_added_in_final: int = Field(0, json_schema_extra={"example": 2})
    not_assessed_in_final: int = Field(0, json_schema_extra={"example": 1})


class SkillGrowthResponse(BaseModel):
    user_id: int = Field(..., json_schema_extra={"example": 12})
    per_skill: list[SkillDelta] = Field(default_factory=list)
    summary: SkillGrowthSummary = Field(default_factory=SkillGrowthSummary)
