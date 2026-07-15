from datetime import date
from decimal import Decimal
from typing import Optional

from pydantic import BaseModel, Field


class WorkLogCreatePayload(BaseModel):
    log_date: date = Field(
        ...,
        description="The calendar date for the worklog (YYYY-MM-DD).",
        json_schema_extra={"example": "2026-07-06"},
    )
    summary: str = Field(
        ...,
        description="Summary of what was worked on.",
        json_schema_extra={"example": "Worked on worklog data model and migrations."},
    )
    hours_spent: Optional[Decimal] = Field(
        default=None,
        description="Number of hours spent.",
        json_schema_extra={"example": "4.50"},
    )


class WorkLogUpdatePayload(BaseModel):
    summary: Optional[str] = Field(
        default=None,
        description="Summary of what was worked on.",
        json_schema_extra={"example": "Updated worklog data model."},
    )
    hours_spent: Optional[Decimal] = Field(
        default=None,
        description="Number of hours spent.",
        json_schema_extra={"example": "5.50"},
    )
    status: Optional[str] = Field(
        default=None,
        description="Worklog status.",
        json_schema_extra={"example": "draft"},
    )


class WorkLogRecord(BaseModel):
    id: int = Field(..., json_schema_extra={"example": 1})
    user_id: int = Field(..., json_schema_extra={"example": 42})
    log_date: str = Field(..., json_schema_extra={"example": "2026-07-06"})
    summary: str = Field(..., json_schema_extra={"example": "Worked on worklog data model."})
    hours_spent: Optional[float] = Field(default=None, json_schema_extra={"example": 4.5})
    status: str = Field(..., json_schema_extra={"example": "draft"})
    self_approved_at: Optional[str] = Field(default=None, json_schema_extra={"example": "2026-07-06T18:42:10"})
    created_at: str = Field(..., json_schema_extra={"example": "2026-07-06T18:42:10"})
    updated_at: str = Field(..., json_schema_extra={"example": "2026-07-06T18:42:10"})


class WorkLogListResponse(BaseModel):
    worklogs: list[WorkLogRecord]
