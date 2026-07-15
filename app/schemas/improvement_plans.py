from __future__ import annotations

from datetime import datetime
from typing import Optional

from pydantic import BaseModel, Field


class DeadlineMissEventCreate(BaseModel):
    deadline_type: str = Field(..., description="Type of deadline missed.", examples=["standup", "task_submission"])
    missed_at: datetime = Field(..., description="When the deadline was missed.")


class ImprovementPlanCreate(BaseModel):
    user_id: int = Field(..., description="The intern being put on a plan.")
    deadline_type: str = Field(..., description="Type of deadline.", examples=["standup", "task_submission"])
    consecutive_ontime_threshold: int = Field(
        default=3, ge=1, description="Number of consecutive on-time completions required for correction."
    )


class ImprovementPlanResponse(BaseModel):
    id: int
    user_id: int
    deadline_type: str
    status: str
    acknowledged_at: Optional[str] = None
    corrected_at: Optional[str] = None
    consecutive_ontime_threshold: int = 3
    consecutive_ontime_count_at_resolution: Optional[int] = None
    created_at: str


class ImprovementPlanAcknowledge(BaseModel):
    acknowledged_at: datetime = Field(..., description="When the intern acknowledged the plan.")


class CorrectionCheckResult(BaseModel):
    plan_id: int
    user_id: int
    deadline_type: str
    was_corrected: bool
    consecutive_ontime_count: int
    message: str


class DeadlineMissEventResponse(BaseModel):
    id: int
    user_id: int
    deadline_type: str
    missed_at: str
    was_ontime_next: Optional[bool] = None
