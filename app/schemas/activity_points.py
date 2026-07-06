from __future__ import annotations

from typing import List, Optional

from pydantic import BaseModel, Field


class ActivityPointEntryPayload(BaseModel):
    activity_key: str = Field(
        ...,
        description="One of the predefined Activity Point Programme activity names.",
        json_schema_extra={"example": "Develop a sustainable water management system"},
    )
    duration_hours: Optional[float] = Field(
        default=None,
        description="Duration of the activity in hours.",
        json_schema_extra={"example": 45.5},
    )
    evidence_description: Optional[str] = Field(
        default=None,
        description="Description or link to documentary proof of the activity.",
        json_schema_extra={"example": "Project report uploaded to the student portal."},
    )


class EvaluateActivityPointEntryPayload(BaseModel):
    status: str = Field(
        ..., description="Review status for the activity entry.", json_schema_extra={"example": "evaluated"}
    )
    points_awarded: int = Field(
        ..., description="Points awarded by the coordinator (0-20).", ge=0, le=20, json_schema_extra={"example": 18}
    )


class TagActivityPointEntryPayload(BaseModel):
    attribute_ids: List[int] = Field(
        default_factory=list,
        description="List of NBA graduate attribute IDs to tag this activity entry with.",
        json_schema_extra={"example": [1, 4, 8]},
    )


class NBAGraduateAttributeRecord(BaseModel):
    id: int = Field(..., json_schema_extra={"example": 1})
    code: str = Field(..., json_schema_extra={"example": "GA1"})
    name: str = Field(..., json_schema_extra={"example": "Engineering Knowledge"})
    description: str = Field(
        default="", json_schema_extra={"example": "Apply engineering fundamentals to solve problems."}
    )


class ActivityPointEntryRecord(BaseModel):
    id: int = Field(..., json_schema_extra={"example": 1})
    user_id: int = Field(..., json_schema_extra={"example": 12})
    activity_key: str = Field(
        ..., json_schema_extra={"example": "Prepare/implement plan to improve education quality in a village"}
    )
    duration_hours: Optional[float] = Field(default=None, json_schema_extra={"example": 45.0})
    evidence_description: str = Field(default="", json_schema_extra={"example": "Report link or notes."})
    status: str = Field(..., json_schema_extra={"example": "draft"})
    points_awarded: Optional[int] = Field(default=None, json_schema_extra={"example": 20})
    evaluated_by: Optional[int] = Field(default=None, json_schema_extra={"example": 5})
    evaluated_at: Optional[str] = Field(default=None, json_schema_extra={"example": "2026-07-05T12:34:56"})
    created_at: str = Field(..., json_schema_extra={"example": "2026-07-05T12:00:00"})
    updated_at: str = Field(..., json_schema_extra={"example": "2026-07-05T12:10:00"})
    attribute_ids: List[int] = Field(default_factory=list, json_schema_extra={"example": [1, 3]})


class ActivityPointEntryListResponse(BaseModel):
    entries: List[ActivityPointEntryRecord]


class NBAGraduateAttributeListResponse(BaseModel):
    attributes: List[NBAGraduateAttributeRecord]


class NBAAttributeCoverageRecord(BaseModel):
    attribute_id: int = Field(..., json_schema_extra={"example": 1})
    code: str = Field(..., json_schema_extra={"example": "GA1"})
    name: str = Field(..., json_schema_extra={"example": "Engineering Knowledge"})
    description: str = Field(
        default="", json_schema_extra={"example": "Apply engineering fundamentals to solve problems."}
    )
    usage_count: int = Field(..., json_schema_extra={"example": 2})


class ActivityPointReportResponse(BaseModel):
    total_entries: int = Field(..., json_schema_extra={"example": 3})
    total_points_awarded: int = Field(..., json_schema_extra={"example": 55})
    coverage: List[NBAAttributeCoverageRecord] = Field(default_factory=list)
