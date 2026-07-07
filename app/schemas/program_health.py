from datetime import date, datetime

from pydantic import BaseModel


class BatchGrowthComputeRequest(BaseModel):
    batch_id: int | None = None  # None = org-wide
    period_start: date
    period_end: date


class BatchGrowthSnapshot(BaseModel):
    id: int
    metric_key: str
    scope_type: str
    scope_id: int | None
    period_start: date
    period_end: date
    value: float | None
    team_count: int | None
    computed_at: datetime


class BatchGrowthTrendResponse(BaseModel):
    snapshots: list[BatchGrowthSnapshot]	