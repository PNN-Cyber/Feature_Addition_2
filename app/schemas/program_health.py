from __future__ import annotations

from datetime import datetime
from typing import Any, Optional

from pydantic import BaseModel


class SnapshotRecordResponse(BaseModel):
    id: int
    scope_type: str
    scope_id: Optional[int]
    metric_key: str
    metric_value: float
    recorded_at: datetime
    period_start: Optional[str]
    period_end: Optional[str]

    model_config = {"from_attributes": True}


class ProgramHealthDetailResponse(BaseModel):
    scope_type: str
    scope_id: Optional[int]
    period_start: str
    period_end: str
    total_interns: int
    sustained_engagement_rate: Optional[float] = None
    mentor_faculty_engagement_consistency: Optional[float] = None
    signals: dict[str, Any]
