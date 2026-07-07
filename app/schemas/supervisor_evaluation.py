from pydantic import BaseModel, Field


class SupervisorEvaluationSignalRecord(BaseModel):
    label: str = Field(..., json_schema_extra={"example": "Standup transparency"})
    available: bool = Field(default=False, json_schema_extra={"example": False})


class SupervisorEvaluationParameterRecord(BaseModel):
    parameter_key: str = Field(..., json_schema_extra={"example": "accepts_responsibility"})
    label: str = Field(..., json_schema_extra={"example": "Accepts responsibility"})
    description: str = Field(
        ...,
        json_schema_extra={"example": "Owns outcomes, including mistakes, without deflecting."},
    )
    rating_scale: list[str] = Field(
        ...,
        json_schema_extra={"example": ["needs_improvement", "satisfactory", "good", "excellent"]},
    )
    supporting_signals: list[SupervisorEvaluationSignalRecord] = Field(default_factory=list)


class SupervisorEvaluationParameterListResponse(BaseModel):
    parameters: list[SupervisorEvaluationParameterRecord] = Field(default_factory=list)


class SupervisorEvaluationRatingPayload(BaseModel):
    intern_id: int = Field(..., description="Intern user ID.", json_schema_extra={"example": 12})
    parameter_key: str = Field(..., json_schema_extra={"example": "accepts_responsibility"})
    rating: str = Field(..., json_schema_extra={"example": "good"})


class SupervisorEvaluationRatingRecord(BaseModel):
    id: int = Field(..., json_schema_extra={"example": 1})
    intern_id: int = Field(..., json_schema_extra={"example": 12})
    intern_name: str = Field(default="", json_schema_extra={"example": "Alice Intern"})
    intern_username: str = Field(default="", json_schema_extra={"example": "alice123"})
    mentor_id: int = Field(..., json_schema_extra={"example": 3})
    mentor_name: str = Field(default="", json_schema_extra={"example": "Bob Mentor"})
    mentor_username: str = Field(default="", json_schema_extra={"example": "bob123"})
    batch_id: int = Field(..., json_schema_extra={"example": 1})
    batch_name: str = Field(default="", json_schema_extra={"example": "Summer 2025"})
    parameter_key: str = Field(..., json_schema_extra={"example": "accepts_responsibility"})
    rating: str = Field(..., json_schema_extra={"example": "good"})
    created_at: str = Field(..., json_schema_extra={"example": "2026-07-07T10:00:00"})
    updated_at: str = Field(..., json_schema_extra={"example": "2026-07-07T10:00:00"})


class SupervisorEvaluationRatingListResponse(BaseModel):
    ratings: list[SupervisorEvaluationRatingRecord] = Field(default_factory=list)
