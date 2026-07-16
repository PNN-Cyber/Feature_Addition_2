from datetime import date, datetime
from typing import Optional

from pydantic import BaseModel, Field


class ScanRequest(BaseModel):
    corpus_username: str = Field(
        ..., description="Corpus username encoded in the QR code.", json_schema_extra={"example": "alice123"}
    )
    event: str = Field(
        ..., description="Event type: 'login' or 'logout'.", json_schema_extra={"example": "login"}
    )


class AttendanceRecord(BaseModel):
    id: int
    user_id: int
    corpus_username: str = Field(default="", json_schema_extra={"example": "alice123"})
    user_name: str = Field(default="", json_schema_extra={"example": "Alice"})
    date: date
    login_time: Optional[datetime] = None
    logout_time: Optional[datetime] = None
    created_by: int
    created_at: datetime
    updated_at: datetime


class ScanResponse(BaseModel):
    status: str = Field(..., json_schema_extra={"example": "ok"})
    event: str = Field(..., json_schema_extra={"example": "login"})
    user_name: str = Field(default="", json_schema_extra={"example": "Alice"})
    corpus_username: str = Field(default="", json_schema_extra={"example": "alice123"})
    timestamp: datetime
    record: AttendanceRecord
