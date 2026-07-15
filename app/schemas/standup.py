from typing import Any, Optional

from pydantic import BaseModel, Field


class StandupOverview(BaseModel):
    scope: str = ""
    actor: dict[str, Any] = Field(default_factory=dict)
    batches: list[dict[str, Any]] = Field(default_factory=list)
    selected_batch_id: Optional[int] = None
    selected_batch_name: str = ""
    summary: dict[str, Any] = Field(default_factory=dict)
    analytics: dict[str, Any] = Field(default_factory=dict)
    users: list[dict[str, Any]] = Field(default_factory=list)


class StandupResponse(BaseModel):
    data: StandupOverview = Field(default_factory=StandupOverview)


class InternStreakStats(BaseModel):
    corpus_username: str = ""
    intern_name: str = ""
    batch_id: Optional[int] = None
    batch_name: str = ""
    current_miss_streak: int = 0
    longest_miss_streak: int = 0
    total_days: int = 0
    submitted_days: int = 0
    missed_days: int = 0
    at_risk: bool = False


class StandupStreaksResponse(BaseModel):
    range_start: str = ""
    range_end: str = ""
    batch_id: Optional[int] = None
    batch_name: str = ""
    threshold: int = 3
    interns: list[InternStreakStats] = Field(default_factory=list)
    at_risk_interns: list[InternStreakStats] = Field(default_factory=list)
    at_risk_count: int = 0
    partial: bool = False
    warnings: list[str] = Field(default_factory=list)
    snapshot_source: str = ""
