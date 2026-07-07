from __future__ import annotations

from typing import List, Optional

from pydantic import BaseModel, Field

VALID_PHASES = frozenset({"baseline", "final"})
PROFICIENCY_LABELS = {1: "beginner", 2: "intermediate", 3: "advanced", 4: "expert"}


class SkillAssessmentPayload(BaseModel):
    user_id: int = Field(..., description="The intern being assessed.")
    skill_name: str = Field(..., description="Name of the skill.", examples=["Python", "Git", "Communication"])
    proficiency: int = Field(..., ge=1, le=4, description="1=beginner, 2=intermediate, 3=advanced, 4=expert")


class SkillAssessmentBulkPayload(BaseModel):
    assessments: List[SkillAssessmentPayload]


class SkillAssessmentResponse(BaseModel):
    id: int
    user_id: int
    skill_name: str
    phase: str
    proficiency: int
    proficiency_label: str
    assessed_by: int
    assessed_by_name: str = ""
    created_at: str


class SkillDelta(BaseModel):
    skill_name: str
    baseline_proficiency: Optional[int] = None
    baseline_label: str = ""
    final_proficiency: Optional[int] = None
    final_label: str = ""
    delta: Optional[int] = None
    delta_label: str = ""


class SkillGrowthResponse(BaseModel):
    user_id: int
    user_name: str = ""
    deltas: List[SkillDelta]
    summary: dict = Field(
        default_factory=lambda: {
            "improved": 0,
            "unchanged": 0,
            "new_in_final": 0,
            "not_assessed_in_final": 0,
        }
    )
