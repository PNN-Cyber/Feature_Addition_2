"""Request/response schemas for QR-based attendance scanning (#134)."""

from typing import Literal, Optional

from pydantic import BaseModel, Field


class AttendanceScanRequest(BaseModel):
    qr_payload: str = Field(
        ...,
        description="Decoded QR payload identifying the intern (currently their corpus_username).",
    )
    event_type: Literal["login", "logout"] = Field(
        ...,
        description="Which event this scan records.",
    )


class AttendanceScanResponse(BaseModel):
    user_id: int
    corpus_username: str
    date: str
    event_type: Literal["login", "logout"]
    login_time: Optional[str] = None
    logout_time: Optional[str] = None
