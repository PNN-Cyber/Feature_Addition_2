from pydantic import BaseModel, Field


class ProjectOpeningCreatePayload(BaseModel):
    title: str = Field(..., min_length=1, max_length=200)
    description: str | None = None
    required_skills: list[str] | None = None
    capacity: int = Field(default=1, ge=1)


class ProjectOpeningUpdatePayload(BaseModel):
    title: str | None = Field(default=None, min_length=1, max_length=200)
    description: str | None = None
    required_skills: list[str] | None = None
    capacity: int | None = Field(default=None, ge=1)


class ProjectOpeningRecord(BaseModel):
    id: int
    batch_id: int
    batch_name: str
    title: str
    description: str | None = None
    required_skills: list[str] | None = None
    capacity: int
    created_by: int | None = None
    creator_name: str
    created_at: str

    model_config = {"from_attributes": True}


class AllotmentPreferenceSubmitPayload(BaseModel):
    opening_ids: list[int]


class AllotmentPreferenceRecord(BaseModel):
    id: int
    user_id: int
    user_name: str
    opening_id: int
    opening_title: str
    rank: int
    submitted_at: str

    model_config = {"from_attributes": True}


class AllotmentResultRecord(BaseModel):
    id: int
    user_id: int
    user_name: str
    opening_id: int | None = None
    opening_title: str
    matched_preference_rank: int | None = None
    skill_fit_score: float | None = None
    finalized_by: int | None = None
    finalizer_name: str
    finalized_at: str

    model_config = {"from_attributes": True}


class AllotmentMatchingPreviewRecord(BaseModel):
    user_id: int
    user_name: str
    opening_id: int | None = None
    opening_title: str
    matched_preference_rank: int | None = None
    skill_fit_score: float | None = None
