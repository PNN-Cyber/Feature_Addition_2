from typing import Optional

from pydantic import BaseModel, Field


class EducationPayload(BaseModel):
    institution_name: str = Field(
        ..., description="Name of the institution.", json_schema_extra={"example": "Indian Institute of Technology"}
    )
    degree: Optional[str] = Field(
        default=None, description="Degree earned.", json_schema_extra={"example": "Bachelor of Technology"}
    )
    field_of_study: Optional[str] = Field(
        default=None, description="Field or major.", json_schema_extra={"example": "Computer Science"}
    )
    start_date: Optional[str] = Field(
        default=None, description="Start date (YYYY-MM-DD).", json_schema_extra={"example": "2020-06-01"}
    )
    end_date: Optional[str] = Field(
        default=None, description="End date (YYYY-MM-DD). Null for currently studying.",
        json_schema_extra={"example": "2024-05-30"}
    )
    grade: Optional[str] = Field(
        default=None, description="Grade or GPA achieved.", json_schema_extra={"example": "8.5 CGPA"}
    )
    description: Optional[str] = Field(
        default=None, description="Optional description of the program.",
        json_schema_extra={"example": "Focused on software engineering and machine learning."}
    )


class EducationUpdatePayload(BaseModel):
    institution_name: Optional[str] = Field(
        default=None, json_schema_extra={"example": "Indian Institute of Technology"}
    )
    degree: Optional[str] = Field(
        default=None, json_schema_extra={"example": "Bachelor of Technology"}
    )
    field_of_study: Optional[str] = Field(
        default=None, json_schema_extra={"example": "Computer Science"}
    )
    start_date: Optional[str] = Field(
        default=None, json_schema_extra={"example": "2020-06-01"}
    )
    end_date: Optional[str] = Field(
        default=None, json_schema_extra={"example": "2024-05-30"}
    )
    grade: Optional[str] = Field(
        default=None, json_schema_extra={"example": "8.5 CGPA"}
    )
    description: Optional[str] = Field(
        default=None, json_schema_extra={"example": "Focused on software engineering and machine learning."}
    )


class EducationRecord(BaseModel):
    id: int = Field(..., json_schema_extra={"example": 1})
    user_id: int = Field(..., json_schema_extra={"example": 42})
    institution_name: str = Field(..., json_schema_extra={"example": "Indian Institute of Technology"})
    degree: str = Field(default="", json_schema_extra={"example": "Bachelor of Technology"})
    field_of_study: str = Field(default="", json_schema_extra={"example": "Computer Science"})
    start_date: str = Field(default="", json_schema_extra={"example": "2020-06-01"})
    end_date: str = Field(default="", json_schema_extra={"example": "2024-05-30"})
    grade: str = Field(default="", json_schema_extra={"example": "8.5 CGPA"})
    description: str = Field(default="", json_schema_extra={"example": "Focused on software engineering."})


class EducationListResponse(BaseModel):
    education: list[EducationRecord] = Field(default_factory=list)
