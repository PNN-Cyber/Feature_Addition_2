from datetime import date
from typing import Any, Optional

from pydantic import BaseModel, Field


class SupervisorEvaluationRatingPayload(BaseModel):
    parameter_key: str = Field(
        ...,
        description="Rubric parameter key.",
        json_schema_extra={"example": "demonstrates_creativity"},
    )
    rating: str = Field(
        ...,
        description="4-point scale rating.",
        json_schema_extra={"example": "good"},
    )
    comment: Optional[str] = Field(
        default=None,
        description="Optional mentor note for this parameter.",
        json_schema_extra={"example": "Presented clearly during demos and standups."},
    )


class SupervisorEvaluationPayload(BaseModel):
    intern_id: int = Field(..., description="Intern being evaluated.", json_schema_extra={"example": 12})
    evaluation_date: Optional[date] = Field(
        default=None,
        description="Evaluation date. Defaults to today.",
        json_schema_extra={"example": "2026-07-07"},
    )
    notes: Optional[str] = Field(default=None, description="Optional overall mentor notes.")
    ratings: list[SupervisorEvaluationRatingPayload] = Field(
        ...,
        description="Per-parameter mentor ratings.",
        json_schema_extra={
            "example": [
                {
                    "parameter_key": "demonstrates_creativity",
                    "rating": "good",
                    "comment": "Suggested an original implementation approach and improved automation.",
                }
            ]
        },
    )


class SupervisorEvaluationRatingRecord(BaseModel):
    parameter_key: str
    label: str
    rating: str
    comment: str = ""
    scale: list[str] = Field(default_factory=list)
    supporting_signals: list[dict[str, Any]] = Field(default_factory=list)


class SupervisorEvaluationParameterRecord(BaseModel):
    parameter_key: str
    label: str
    description: str = ""
    scale: list[str] = Field(default_factory=list)
    supporting_signal_keys: list[str] = Field(default_factory=list)
    supporting_signals: list[dict[str, Any]] = Field(default_factory=list)


class SupervisorEvaluationRecord(BaseModel):
    id: int
    intern_id: int
    intern_name: str = ""
    mentor_id: int
    mentor_name: str = ""
    batch_id: int
    batch_name: str = ""
    evaluation_date: str
    notes: str = ""
    ratings: list[SupervisorEvaluationRatingRecord] = Field(default_factory=list)
    parameters: list[SupervisorEvaluationParameterRecord] = Field(default_factory=list)


class SupervisorEvaluationListResponse(BaseModel):
    evaluations: list[SupervisorEvaluationRecord] = Field(default_factory=list)


class SupervisorEvaluationParametersResponse(BaseModel):
    parameters: list[SupervisorEvaluationParameterRecord] = Field(default_factory=list)


class SupervisorEvaluationFormResponse(BaseModel):
    intern_id: int
    intern_name: str = ""
    batch_id: int
    batch_name: str = ""
    parameters: list[SupervisorEvaluationParameterRecord] = Field(default_factory=list)
