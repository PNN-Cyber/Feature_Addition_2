from datetime import date, datetime
from typing import Optional

from pydantic import BaseModel, ConfigDict, Field


class SiteVisitBase(BaseModel):
    user_id: int = Field(..., description="ID of the intern being visited")
    visit_date: date = Field(..., description="Date of the surprise visit")
    intern_present: bool = Field(..., description="Was the intern present?")
    prior_intimation_given: Optional[bool] = Field(None, description="Did the intern notify in advance if absent?")
    remarks: Optional[str] = Field(None, description="Faculty observations or remarks")


class SiteVisitCreate(SiteVisitBase):
    pass


class SiteVisitResponse(SiteVisitBase):
    id: int
    visited_by: int = Field(..., description="ID of the faculty member who made the visit")
    flagged: bool = Field(..., description="True if absent without prior intimation and no approved leave")
    created_at: datetime

    model_config = ConfigDict(from_attributes=True)
