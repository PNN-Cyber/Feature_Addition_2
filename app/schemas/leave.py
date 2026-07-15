from typing import Optional

from pydantic import BaseModel, Field


class LeaveRequestPayload(BaseModel):
    leave_type: str = Field(..., description="'privileged' or 'sick'.", json_schema_extra={"example": "privileged"})
    start_date: str = Field(..., description="ISO date (YYYY-MM-DD).", json_schema_extra={"example": "2026-08-10"})
    end_date: str = Field(..., description="ISO date (YYYY-MM-DD).", json_schema_extra={"example": "2026-08-10"})
    half_day: bool = Field(default=False, json_schema_extra={"example": False})
    reason: Optional[str] = Field(default=None, json_schema_extra={"example": "Family function"})


class LeaveReviewPayload(BaseModel):
    approve: bool = Field(..., description="True to approve, false to reject.", json_schema_extra={"example": True})


class LeaveRequestRecord(BaseModel):
    id: int
    user_id: int
    user_name: str = ""
    batch_id: Optional[int] = None
    leave_type: str
    start_date: str
    end_date: str
    half_day: bool = False
    reason: str = ""
    status: str
    reviewed_by: Optional[int] = None
    reviewer_name: str = ""
    reviewed_at: str = ""
    created_at: str


class LeaveRequestListResponse(BaseModel):
    leave_requests: list[LeaveRequestRecord]


class LeaveBalanceResponse(BaseModel):
    user_id: int
    year: int
    privileged_allocated: float
    privileged_taken: float
    privileged_remaining: float
    sick_allocated: float
    sick_taken: float
    sick_remaining: float


class HolidayPayload(BaseModel):
    date: str = Field(..., description="ISO date (YYYY-MM-DD).", json_schema_extra={"example": "2026-01-26"})
    name: str = Field(..., description="Holiday name.", json_schema_extra={"example": "Republic Day"})


class HolidayUpdatePayload(BaseModel):
    date: Optional[str] = Field(default=None, json_schema_extra={"example": "2026-01-26"})
    name: Optional[str] = Field(default=None, json_schema_extra={"example": "Republic Day"})


class HolidayRecord(BaseModel):
    id: int
    date: str
    name: str


class HolidayListResponse(BaseModel):
    holidays: list[HolidayRecord]
