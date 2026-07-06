from datetime import date
from typing import Optional

from pydantic import BaseModel, ConfigDict, Field


class ExperienceBase(BaseModel):
    title: str = Field(..., max_length=255)
    organization: str = Field(..., max_length=255)
    employment_type: Optional[str] = Field(None, max_length=50)
    location: Optional[str] = Field(None, max_length=255)
    start_date: Optional[date] = None
    end_date: Optional[date] = None
    description: Optional[str] = None


class ExperienceCreate(ExperienceBase):
    pass


class ExperienceUpdate(BaseModel):
    title: Optional[str] = Field(None, max_length=255)
    organization: Optional[str] = Field(None, max_length=255)
    employment_type: Optional[str] = Field(None, max_length=50)
    location: Optional[str] = Field(None, max_length=255)
    start_date: Optional[date] = None
    end_date: Optional[date] = None
    description: Optional[str] = None


class ExperienceResponse(ExperienceBase):
    id: int
    user_id: int

    model_config = ConfigDict(from_attributes=True)
