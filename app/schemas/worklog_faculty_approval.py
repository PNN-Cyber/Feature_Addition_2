from datetime import date, datetime
from typing import Literal, Optional

from pydantic import BaseModel, Field


class FacultyPendingWeekRecord(BaseModel):
    user_id: int = Field(..., json_schema_extra={"example": 12})
    intern_name: str = Field(..., json_schema_extra={"example": "Alice"})
    intern_corpus_username: str = Field(..., json_schema_extra={"example": "alice123"})
    week_start_date: date = Field(..., description="ISO week Monday.", json_schema_extra={"example": "2026-07-06"})
    status: str = Field(default="pending", json_schema_extra={"example": "pending"})
    comments: Optional[str] = Field(default=None, json_schema_extra={"example": "Looks good."})
    daily_entry_count: int = Field(..., json_schema_extra={"example": 5})


class FacultyPendingWeeksResponse(BaseModel):
    weeks: list[FacultyPendingWeekRecord] = Field(default_factory=list)


class FacultyApprovalActionPayload(BaseModel):
    status: Literal["approved", "rejected"] = Field(..., json_schema_extra={"example": "approved"})
    comments: Optional[str] = Field(default=None, json_schema_extra={"example": "Please add more detail next week."})


class FacultyApprovalRecord(BaseModel):
    id: int = Field(..., json_schema_extra={"example": 3})
    user_id: int = Field(..., json_schema_extra={"example": 12})
    intern_name: str = Field(default="", json_schema_extra={"example": "Alice"})
    intern_corpus_username: str = Field(default="", json_schema_extra={"example": "alice123"})
    week_start_date: date = Field(..., json_schema_extra={"example": "2026-07-06"})
    approved_by: int = Field(..., json_schema_extra={"example": 7})
    faculty_name: str = Field(default="", json_schema_extra={"example": "Dr. Rao"})
    status: str = Field(..., json_schema_extra={"example": "approved"})
    comments: Optional[str] = Field(default=None, json_schema_extra={"example": "Looks good."})
    approved_at: Optional[datetime] = Field(default=None, json_schema_extra={"example": "2026-07-13T10:30:00"})


class FacultyApprovalListResponse(BaseModel):
    approvals: list[FacultyApprovalRecord] = Field(default_factory=list)
