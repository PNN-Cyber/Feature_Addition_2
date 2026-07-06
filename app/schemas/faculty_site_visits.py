from datetime import date

from pydantic import BaseModel, Field


class FacultySiteVisitCreatePayload(BaseModel):
    user_id: int = Field(..., description="Intern user ID.", json_schema_extra={"example": 12})
    visit_date: date = Field(..., description="Date of the site visit.", json_schema_extra={"example": "2026-07-06"})
    intern_present: bool = Field(..., description="Whether the intern was present during the visit.")
    prior_intimation_given: bool | None = Field(
        default=None,
        description="Whether the intern informed faculty in advance when absent.",
        json_schema_extra={"example": False},
    )
    remarks: str | None = Field(default=None, description="Faculty observations or remarks.")


class FacultySiteVisitRecord(BaseModel):
    id: int
    user_id: int
    intern_name: str = ""
    intern_username: str = ""
    visited_by: int
    faculty_name: str = ""
    faculty_username: str = ""
    batch_id: int | None = None
    batch_name: str = ""
    visit_date: str
    intern_present: bool
    prior_intimation_given: bool | None = None
    remarks: str = ""
    flagged: bool
    created_at: str = ""


class FacultySiteVisitListResponse(BaseModel):
    visits: list[FacultySiteVisitRecord] = Field(default_factory=list)
