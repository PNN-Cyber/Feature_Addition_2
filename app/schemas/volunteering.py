from __future__ import annotations

from datetime import date
from typing import Optional

from pydantic import BaseModel, Field, model_validator


class VolunteeringBase(BaseModel):
    organization: str = Field(
        ...,
        min_length=1,
        max_length=255,
        description="Organization where the user volunteered.",
        json_schema_extra={"example": "Swecha"},
    )
    role: Optional[str] = Field(default=None, max_length=255, json_schema_extra={"example": "Volunteer Mentor"})
    cause: Optional[str] = Field(default=None, max_length=255, json_schema_extra={"example": "Open source education"})
    start_date: Optional[date] = Field(default=None, json_schema_extra={"example": "2026-01-01"})
    end_date: Optional[date] = Field(default=None, json_schema_extra={"example": "2026-03-31"})
    description: Optional[str] = Field(
        default=None,
        json_schema_extra={"example": "Helped organize onboarding sessions and project reviews."},
    )

    @model_validator(mode="after")
    def validate_date_order(self):
        if self.start_date is not None and self.end_date is not None and self.start_date > self.end_date:
            raise ValueError("start_date must be before or equal to end_date.")
        return self


class VolunteeringPayload(VolunteeringBase):
    pass


class VolunteeringUpdatePayload(BaseModel):
    organization: Optional[str] = Field(default=None, min_length=1, max_length=255)
    role: Optional[str] = Field(default=None, max_length=255)
    cause: Optional[str] = Field(default=None, max_length=255)
    start_date: Optional[date] = None
    end_date: Optional[date] = None
    description: Optional[str] = None

    @model_validator(mode="after")
    def validate_date_order(self):
        if self.start_date is not None and self.end_date is not None and self.start_date > self.end_date:
            raise ValueError("start_date must be before or equal to end_date.")
        return self


class VolunteeringRecord(BaseModel):
    id: int = Field(..., json_schema_extra={"example": 1})
    user_id: int = Field(..., json_schema_extra={"example": 12})
    organization: str = Field(..., json_schema_extra={"example": "Swecha"})
    role: str = Field(default="", json_schema_extra={"example": "Volunteer Mentor"})
    cause: str = Field(default="", json_schema_extra={"example": "Open source education"})
    start_date: str = Field(default="", json_schema_extra={"example": "2026-01-01"})
    end_date: str = Field(default="", json_schema_extra={"example": ""})
    description: str = Field(default="", json_schema_extra={"example": "Helped organize onboarding sessions."})
    is_current: bool = Field(default=False, json_schema_extra={"example": True})
    status: str = Field(default="", json_schema_extra={"example": "Currently volunteering"})


class VolunteeringListResponse(BaseModel):
    volunteering: list[VolunteeringRecord] = Field(default_factory=list)
