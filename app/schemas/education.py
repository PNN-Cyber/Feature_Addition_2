from datetime import date
from typing import Optional

from pydantic import BaseModel, Field


class EducationBase(BaseModel):
    institution_name: str = Field(..., min_length=1, max_length=255)
    degree: Optional[str] = Field(default=None, max_length=255)
    field_of_study: Optional[str] = Field(default=None, max_length=255)
    start_date: Optional[date] = None
    end_date: Optional[date] = None
    grade: Optional[str] = Field(default=None, max_length=50)
    description: Optional[str] = None


class EducationCreatePayload(EducationBase):
    pass


class EducationUpdatePayload(BaseModel):
    institution_name: Optional[str] = Field(default=None, min_length=1, max_length=255)
    degree: Optional[str] = Field(default=None, max_length=255)
    field_of_study: Optional[str] = Field(default=None, max_length=255)
    start_date: Optional[date] = None
    end_date: Optional[date] = None
    grade: Optional[str] = Field(default=None, max_length=50)
    description: Optional[str] = None


class EducationRecord(EducationBase):
    id: int
    user_id: int

    model_config = {"from_attributes": True}
