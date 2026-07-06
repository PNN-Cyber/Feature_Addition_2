from typing import Optional

from pydantic import BaseModel, Field


class WorklogApprovalRecord(BaseModel):
    id: int = Field(..., json_schema_extra={"example": 1})
    user_id: int = Field(..., json_schema_extra={"example": 12})
    user_name: str = Field(default="", json_schema_extra={"example": "Alice"})
    user_corpus_username: str = Field(default="", json_schema_extra={"example": "alice123"})
    week_start_date: str = Field(
        ..., description="Monday of the ISO week.", json_schema_extra={"example": "2026-10-26"}
    )
    approved_by: int = Field(..., json_schema_extra={"example": 7})
    approver_name: str = Field(default="", json_schema_extra={"example": "Dr. Carol Faculty"})
    status: str = Field(..., json_schema_extra={"example": "pending"})
    comments: str = Field(default="", json_schema_extra={"example": ""})
    approved_at: str = Field(default="", json_schema_extra={"example": ""})


class WorklogApprovalListResponse(BaseModel):
    approvals: list[WorklogApprovalRecord] = Field(default_factory=list)


class WorklogApprovalActionPayload(BaseModel):
    action: str = Field(
        ...,
        description="'approved' or 'rejected'.",
        json_schema_extra={"example": "approved"},
    )
    comments: Optional[str] = Field(
        default=None,
        description="Optional comments, shown to the intern — especially useful on rejection.",
        json_schema_extra={"example": "Please log Wednesday's tasks in more detail."},
    )


class WorkLogRecord(BaseModel):
    id: int = Field(..., json_schema_extra={"example": 1})
    user_id: int = Field(..., json_schema_extra={"example": 12})
    log_date: str = Field(..., json_schema_extra={"example": "2026-10-26"})
    summary: str = Field(..., json_schema_extra={"example": "Worked on the auth flow refactor."})
    hours_spent: Optional[float] = Field(default=None, json_schema_extra={"example": 4.5})
    status: str = Field(..., description="'draft' or 'self_approved'.", json_schema_extra={"example": "draft"})
    self_approved_at: str = Field(default="", json_schema_extra={"example": ""})
    created_at: str = Field(default="", json_schema_extra={"example": "2026-10-26T18:00:00"})
    updated_at: str = Field(default="", json_schema_extra={"example": "2026-10-26T18:00:00"})


class WorkLogListResponse(BaseModel):
    worklogs: list[WorkLogRecord] = Field(default_factory=list)


class WorkLogUpsertPayload(BaseModel):
    summary: str = Field(
        ...,
        description="Free-form description of what was worked on.",
        json_schema_extra={"example": "Fixed CI pipeline."},
    )
    hours_spent: Optional[float] = Field(
        default=None, description="Optional hours logged for the day.", json_schema_extra={"example": 6.0}
    )
