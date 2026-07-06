from datetime import date
from typing import Optional

from pydantic import BaseModel, ConfigDict, Field


class VolunteeringBase(BaseModel):
    organization: str = Field(..., max_length=255, description="Name of the organization")
    role: Optional[str] = Field(None, max_length=255, description="Role or title held")
    cause: Optional[str] = Field(None, max_length=255, description="Cause supported")
    start_date: Optional[date] = Field(None, description="When the volunteering started")
    end_date: Optional[date] = Field(None, description="When it ended. Null means currently active.")
    description: Optional[str] = Field(None, description="Detailed description of the work")


class VolunteeringCreate(VolunteeringBase):
    pass


class VolunteeringUpdate(BaseModel):
    organization: Optional[str] = Field(None, max_length=255)
    role: Optional[str] = Field(None, max_length=255)
    cause: Optional[str] = Field(None, max_length=255)
    start_date: Optional[date] = None
    end_date: Optional[date] = None
    description: Optional[str] = None


class VolunteeringResponse(VolunteeringBase):
    id: int
    user_id: int

    model_config = ConfigDict(from_attributes=True)
