from typing import Any

from pydantic import BaseModel, Field


class MoodleLoginPayload(BaseModel):
    username: str = Field(..., description="Moodle username.", json_schema_extra={"example": "alice"})
    password: str = Field(..., description="Moodle account password.", json_schema_extra={"example": "yourpassword"})


class MoodleLoginResponse(BaseModel):
    token: str = Field(..., json_schema_extra={"example": "abc123..."})
    token_type: str = Field(default="moodle", json_schema_extra={"example": "moodle"})


class TrainingCourseProgress(BaseModel):
    course_id: int
    course_name: str = ""
    completion_percentage: float = 0.0
    activities: list[dict[str, Any]] = Field(default_factory=list)
    grades: dict[str, Any] = Field(default_factory=dict)


class TrainingProgressResponse(BaseModel):
    moodle_userid: int
    courses: list[TrainingCourseProgress]
