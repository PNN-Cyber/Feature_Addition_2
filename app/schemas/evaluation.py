from typing import Any, Optional

from pydantic import BaseModel, Field

from internship_activity_tracker.infrastructure.models import VALID_RATINGS


class RatingUpsertPayload(BaseModel):
    intern_id: int = Field(..., description="ID of the intern being rated.")
    batch_id: int = Field(..., description="Batch the intern belongs to.")
    parameter_key: str = Field(
        ...,
        description="The evaluation parameter being rated.",
        json_schema_extra={"example": "writes_effectively"},
    )
    rating: str = Field(
        ...,
        description="Rating on the 4-point scale.",
        json_schema_extra={"example": "good"},
    )
    note: Optional[str] = Field(default=None, description="Optional mentor note.")


class RatingRecord(BaseModel):
    id: int
    intern_id: int
    mentor_id: int
    mentor_name: str = ""
    batch_id: int
    parameter_key: str
    rating: str
    note: str = ""
    created_at: str
    updated_at: str = ""


class RatingsListResponse(BaseModel):
    ratings: list[RatingRecord]


class RatingsWithSignalsResponse(BaseModel):
    ratings: list[RatingRecord]
    data_signals: dict[str, Any] = Field(default_factory=dict)


class ParameterInfo(BaseModel):
    key: str
    label: str


class ParametersListResponse(BaseModel):
    parameters: list[ParameterInfo]
    valid_ratings: list[str] = Field(
        default_factory=lambda: sorted(VALID_RATINGS),
    )
