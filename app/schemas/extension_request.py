from __future__ import annotations

from typing import Optional

from pydantic import BaseModel, Field


class ExtensionRequestCreate(BaseModel):
    requested_weeks: int = Field(
        ...,
        description="Number of weeks to extend the internship (max 26).",
        json_schema_extra={"example": 12},
    )
    summary_document_id: int = Field(
        ...,
        description="ID of the auto-generated internship summary document.",
        json_schema_extra={"example": 101},
    )
    sop: str = Field(
        ...,
        description="Statement of Purpose written by the intern.",
        json_schema_extra={"example": "I want to continue working on..."},
    )


class ExtensionRequestReview(BaseModel):
    action: str = Field(
        ...,
        description="Action to take: 'approve' or 'reject'.",
        json_schema_extra={"example": "approve"},
    )
    comments: Optional[str] = Field(
        default=None,
        description="Review comments.",
        json_schema_extra={"example": "Excellent work so far, extension approved."},
    )


class ExtensionRequestResponse(BaseModel):
    id: int = Field(..., json_schema_extra={"example": 1})
    user_id: int = Field(..., json_schema_extra={"example": 12})
    user_name: str = Field(..., json_schema_extra={"example": "Alice"})
    requested_weeks: int = Field(..., json_schema_extra={"example": 12})
    current_end_date: str = Field(..., json_schema_extra={"example": "2025-08-31"})
    requested_end_date: str = Field(..., json_schema_extra={"example": "2025-11-23"})
    summary_document_id: int = Field(..., json_schema_extra={"example": 101})
    sop: str = Field(..., json_schema_extra={"example": "..."})
    status: str = Field(..., json_schema_extra={"example": "pending"})
    reviewed_by: Optional[int] = Field(default=None, json_schema_extra={"example": 2})
    reviewed_by_name: Optional[str] = Field(default=None, json_schema_extra={"example": "Bob (Mentor)"})
    reviewed_at: Optional[str] = Field(default=None, json_schema_extra={"example": "2026-07-07T12:00:00Z"})
    comments: Optional[str] = Field(default=None, json_schema_extra={"example": "..."})
    submitted_at: str = Field(..., json_schema_extra={"example": "2026-07-07T10:00:00Z"})
