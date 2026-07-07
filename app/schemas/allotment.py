from typing import Optional

from pydantic import BaseModel, Field


class ProjectOpeningPayload(BaseModel):
    batch_id: int = Field(..., json_schema_extra={"example": 1})
    title: str = Field(..., max_length=200, json_schema_extra={"example": "Frontend Dashboard"})
    description: Optional[str] = Field(default=None, json_schema_extra={"example": "Build internal dashboard views."})
    required_skills: list[str] = Field(default_factory=list, json_schema_extra={"example": ["React", "TypeScript"]})
    capacity: int = Field(..., ge=1, json_schema_extra={"example": 4})


class ProjectOpeningUpdatePayload(BaseModel):
    title: Optional[str] = Field(default=None, max_length=200, json_schema_extra={"example": "Frontend Dashboard"})
    description: Optional[str] = Field(default=None, json_schema_extra={"example": "Build internal dashboard views."})
    required_skills: Optional[list[str]] = Field(default=None, json_schema_extra={"example": ["React", "TypeScript"]})
    capacity: Optional[int] = Field(default=None, ge=1, json_schema_extra={"example": 4})


class ProjectOpeningRecord(BaseModel):
    id: int
    batch_id: int
    batch_name: str = ""
    title: str
    description: str = ""
    required_skills: list[str] = Field(default_factory=list)
    capacity: int
    created_by: Optional[int] = None
    created_at: str = ""


class ProjectOpeningListResponse(BaseModel):
    openings: list[ProjectOpeningRecord] = Field(default_factory=list)


class AllotmentPreferencePayload(BaseModel):
    opening_ids: list[int] = Field(
        ..., description="Opening IDs ordered from most preferred to least preferred.", json_schema_extra={"example": [3, 1, 2]}
    )


class AllotmentPreferenceRecord(BaseModel):
    id: int
    user_id: int
    opening_id: int
    opening_title: str = ""
    rank: int
    submitted_at: str = ""


class AllotmentPreferenceListResponse(BaseModel):
    preferences: list[AllotmentPreferenceRecord] = Field(default_factory=list)


class AllotmentPreviewRecord(BaseModel):
    user_id: int
    opening_id: Optional[int] = None
    matched_preference_rank: Optional[int] = None
    skill_fit_score: Optional[float] = None


class AllotmentPreviewResponse(BaseModel):
    results: list[AllotmentPreviewRecord] = Field(default_factory=list)


class AllotmentResultRecord(BaseModel):
    id: int
    user_id: int
    user_name: str = ""
    user_corpus_username: str = ""
    opening_id: Optional[int] = None
    opening_title: str = ""
    matched_preference_rank: Optional[int] = None
    skill_fit_score: Optional[float] = None
    finalized_by: Optional[int] = None
    finalized_at: str = ""


class AllotmentResultListResponse(BaseModel):
    results: list[AllotmentResultRecord] = Field(default_factory=list)
