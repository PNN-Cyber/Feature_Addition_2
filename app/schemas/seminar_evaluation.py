from datetime import date, datetime
from typing import List, Literal, Optional

from pydantic import BaseModel, ConfigDict, Field

# Define the allowed grading scale
GradeLiteral = Literal["Satisfactory", "Good", "Excellent"]


class CommitteeMemberCreate(BaseModel):
    faculty_id: int


class SeminarEvaluationBase(BaseModel):
    conducted_at: date
    quality_of_content: GradeLiteral
    planning_and_organization: GradeLiteral
    effectiveness_of_presentation: GradeLiteral
    depth_of_knowledge: GradeLiteral
    overall_result: GradeLiteral
    remarks: Optional[str] = None


class SeminarEvaluationCreate(SeminarEvaluationBase):
    user_id: int
    committee_member_ids: List[int] = Field(..., min_length=1)


class CommitteeMemberResponse(BaseModel):
    faculty_id: int

    model_config = ConfigDict(from_attributes=True)


class SeminarEvaluationResponse(SeminarEvaluationBase):
    id: int
    user_id: int
    recorded_by: int
    created_at: datetime
    committee_members: List[CommitteeMemberResponse]

    model_config = ConfigDict(from_attributes=True)
