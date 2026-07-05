from typing import Optional

from pydantic import BaseModel, Field


class InstitutionAnalyticsRow(BaseModel):
    institution_name: str = Field(..., json_schema_extra={"example": "ICFAI University"})
    institution_id: Optional[str] = Field(default=None, json_schema_extra={"example": "INST001"})
    intern_count: int = Field(..., json_schema_extra={"example": 12})
    avg_score: float = Field(..., json_schema_extra={"example": 34.5})
    avg_standup_rate: float = Field(..., description="0.0-1.0", json_schema_extra={"example": 0.82})
    avg_audio_contributions: float = Field(..., json_schema_extra={"example": 5.4})
    avg_time_logged_hours: float = Field(..., json_schema_extra={"example": 18.2})
    intern_ids: list[int] = Field(default_factory=list)


class InstitutionAnalyticsResponse(BaseModel):
    batch_id: Optional[int] = Field(default=None, json_schema_extra={"example": 1})
    window_days: int = Field(..., json_schema_extra={"example": 7})
    sort_by: str = Field(..., json_schema_extra={"example": "avg_score"})
    institutions: list[InstitutionAnalyticsRow]


class InstitutionInternRow(BaseModel):
    id: int
    name: str
    corpus_username: str
    batch_id: Optional[int] = None
    batch_name: str = ""
    score: int = 0
    submission_rate: float = 0.0
    audio_contributions: int = 0


class InstitutionDrilldownResponse(BaseModel):
    institution_name: str
    interns: list[InstitutionInternRow]
