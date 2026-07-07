"""
Pydantic schemas for the /api/corroboration router.
"""

from __future__ import annotations

from datetime import date
from typing import Optional

from pydantic import BaseModel, Field

# ── Requests ─────────────────────────────────────────────────────────────────


class ResolveFlagRequest(BaseModel):
    """Payload to resolve/dismiss a corroboration flag with a note."""

    note: str = Field(
        ...,
        description="Resolution note explaining why the flag is being resolved.",
        min_length=1,
        examples=["Valid reason for standup without activity"],
    )


class RunCheckRequest(BaseModel):
    """Payload to trigger a standup/activity corroboration check."""

    user_id: int = Field(..., description="ID of the intern to check.")
    check_date: date = Field(..., description="Date to run the check for (YYYY-MM-DD).")


# ── Responses ─────────────────────────────────────────────────────────────────


class CorroborationFlagResponse(BaseModel):
    """Response representing a corroboration flag record."""

    id: int
    user_id: int
    check_type: str
    related_parameter_key: str
    flagged_date: str
    resolved: bool
    resolution_note: str
    resolved_by: Optional[int] = None
    resolved_at: Optional[str] = None
    created_at: str

    # Flattened intern details
    intern_name: str
    corpus_username: str
