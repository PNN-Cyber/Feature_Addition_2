from typing import Optional

from pydantic import BaseModel, Field


class AttendanceRecord(BaseModel):
    id: int = Field(..., json_schema_extra={"example": 1})
    user_id: int = Field(..., json_schema_extra={"example": 12})
    user_name: str = Field(default="", json_schema_extra={"example": "Alice"})
    corpus_username: str = Field(default="", json_schema_extra={"example": "alice123"})
    date: str = Field(..., json_schema_extra={"example": "2026-06-28"})
    login_time: str = Field(..., json_schema_extra={"example": "2026-06-28T09:15:00"})
    logout_time: Optional[str] = Field(default=None, json_schema_extra={"example": "2026-06-28T17:30:00"})
    scanned_by: int = Field(..., json_schema_extra={"example": 3})
    scanned_by_name: str = Field(default="", json_schema_extra={"example": "Bob Mentor"})


class CheckInResponse(BaseModel):
    status: str = Field("ok", json_schema_extra={"example": "ok"})
    message: str = Field(..., json_schema_extra={"example": "Check-in recorded for Alice at 09:15"})
    record: AttendanceRecord = Field(...)


class CheckOutResponse(BaseModel):
    status: str = Field("ok", json_schema_extra={"example": "ok"})
    message: str = Field(..., json_schema_extra={"example": "Check-out recorded for Alice at 17:30"})
    record: AttendanceRecord = Field(...)


class QRCodePayload(BaseModel):
    user_id: int = Field(..., json_schema_extra={"example": 12})
    corpus_username: str = Field(..., json_schema_extra={"example": "alice123"})


class QRCodeResponse(BaseModel):
    data: QRCodePayload = Field(...)


class UserAttendanceListResponse(BaseModel):
    records: list[AttendanceRecord] = Field(default_factory=list)
    total: int = Field(0, json_schema_extra={"example": 5})
    user_id: int = Field(..., json_schema_extra={"example": 12})
    user_name: str = Field(default="", json_schema_extra={"example": "Alice"})


class AttendanceListResponse(BaseModel):
    records: list[AttendanceRecord] = Field(default_factory=list)
    total: int = Field(0, json_schema_extra={"example": 5})
    date: str = Field(..., json_schema_extra={"example": "2026-06-28"})
