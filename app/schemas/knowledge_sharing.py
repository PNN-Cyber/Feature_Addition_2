from typing import Optional

from pydantic import BaseModel, Field


class PeerKudosPayload(BaseModel):
    recipient_user_id: int = Field(..., json_schema_extra={"example": 42})
    note: str = Field(
        ..., description="Short thanks message.", json_schema_extra={"example": "Thanks for the debugging help!"}
    )


class KnowledgeSharingEventRecord(BaseModel):
    id: int
    helper_user_id: int
    helper_name: str = ""
    recipient_user_id: Optional[int] = None
    recipient_name: str = ""
    source_type: str
    reference: str = ""
    note: str = ""
    detected_at: str


class KnowledgeSharingEventListResponse(BaseModel):
    events: list[KnowledgeSharingEventRecord]


class DetectEventsPayload(BaseModel):
    project_ids: list[int] = Field(..., json_schema_extra={"example": [101, 202]})
    since: Optional[str] = Field(default=None, json_schema_extra={"example": "2026-06-01"})
    until: Optional[str] = Field(default=None, json_schema_extra={"example": "2026-06-30"})


class DetectEventsResponse(BaseModel):
    created: int = Field(..., description="Number of new events inserted (duplicates are skipped).")
