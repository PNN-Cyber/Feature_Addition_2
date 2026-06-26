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
