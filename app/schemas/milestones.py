from __future__ import annotations

from datetime import date
from typing import Optional

from pydantic import BaseModel, Field, field_validator, model_validator

MILESTONE_STATUSES = {"active", "closed"}
TASK_STATUSES = {"pending", "in_progress", "completed"}


def _clean_optional_text(value: str | None) -> str | None:
    if value is None:
        return None
    clean = value.strip()
    return clean or None


class MilestonePayload(BaseModel):
    title: str = Field(..., min_length=1, max_length=120, json_schema_extra={"example": "Week 1 Onboarding"})
    description: Optional[str] = Field(default=None, json_schema_extra={"example": "Finish setup and first PR."})
    week_number: Optional[int] = Field(default=None, ge=1, json_schema_extra={"example": 1})
    start_date: date = Field(..., json_schema_extra={"example": "2026-07-06"})
    due_date: date = Field(..., json_schema_extra={"example": "2026-07-12"})
    batch_id: int = Field(..., json_schema_extra={"example": 1})
    team_id: Optional[int] = Field(default=None, json_schema_extra={"example": 3})
    status: str = Field(default="active", json_schema_extra={"example": "active"})

    @field_validator("title")
    @classmethod
    def title_required(cls, value: str) -> str:
        clean = value.strip()
        if not clean:
            raise ValueError("Title cannot be empty.")
        return clean

    @field_validator("description")
    @classmethod
    def clean_description(cls, value: str | None) -> str | None:
        return _clean_optional_text(value)

    @field_validator("status")
    @classmethod
    def valid_status(cls, value: str) -> str:
        if value not in MILESTONE_STATUSES:
            raise ValueError("Milestone status must be active or closed.")
        return value

    @model_validator(mode="after")
    def valid_dates(self):
        if self.due_date < self.start_date:
            raise ValueError("Due date cannot be before start date.")
        return self


class MilestoneUpdatePayload(BaseModel):
    title: Optional[str] = Field(default=None, min_length=1, max_length=120)
    description: Optional[str] = None
    week_number: Optional[int] = Field(default=None, ge=1)
    start_date: Optional[date] = None
    due_date: Optional[date] = None
    batch_id: Optional[int] = None
    team_id: Optional[int] = None
    status: Optional[str] = None

    @field_validator("title")
    @classmethod
    def title_required(cls, value: str | None) -> str | None:
        if value is None:
            return None
        clean = value.strip()
        if not clean:
            raise ValueError("Title cannot be empty.")
        return clean

    @field_validator("description")
    @classmethod
    def clean_description(cls, value: str | None) -> str | None:
        return _clean_optional_text(value)

    @field_validator("status")
    @classmethod
    def valid_status(cls, value: str | None) -> str | None:
        if value is not None and value not in MILESTONE_STATUSES:
            raise ValueError("Milestone status must be active or closed.")
        return value

    @model_validator(mode="after")
    def valid_dates(self):
        if self.start_date and self.due_date and self.due_date < self.start_date:
            raise ValueError("Due date cannot be before start date.")
        return self


class TaskPayload(BaseModel):
    title: str = Field(..., min_length=1, max_length=160, json_schema_extra={"example": "Submit first PR"})
    description: Optional[str] = Field(default=None, json_schema_extra={"example": "Open a merge request for review."})
    assigned_to: int = Field(..., json_schema_extra={"example": 5})
    estimated_hours: Optional[int] = Field(default=None, ge=0, json_schema_extra={"example": 4})
    status: str = Field(default="pending", json_schema_extra={"example": "pending"})

    @field_validator("title")
    @classmethod
    def title_required(cls, value: str) -> str:
        clean = value.strip()
        if not clean:
            raise ValueError("Title cannot be empty.")
        return clean

    @field_validator("description")
    @classmethod
    def clean_description(cls, value: str | None) -> str | None:
        return _clean_optional_text(value)

    @field_validator("status")
    @classmethod
    def valid_status(cls, value: str) -> str:
        if value not in TASK_STATUSES:
            raise ValueError("Task status must be pending, in_progress, or completed.")
        return value


class TaskUpdatePayload(BaseModel):
    title: Optional[str] = Field(default=None, min_length=1, max_length=160)
    description: Optional[str] = None
    assigned_to: Optional[int] = None
    estimated_hours: Optional[int] = Field(default=None, ge=0)
    status: Optional[str] = None

    @field_validator("title")
    @classmethod
    def title_required(cls, value: str | None) -> str | None:
        if value is None:
            return None
        clean = value.strip()
        if not clean:
            raise ValueError("Title cannot be empty.")
        return clean

    @field_validator("description")
    @classmethod
    def clean_description(cls, value: str | None) -> str | None:
        return _clean_optional_text(value)

    @field_validator("status")
    @classmethod
    def valid_status(cls, value: str | None) -> str | None:
        if value is not None and value not in TASK_STATUSES:
            raise ValueError("Task status must be pending, in_progress, or completed.")
        return value


class TaskStatusPayload(BaseModel):
    status: str = Field(..., json_schema_extra={"example": "completed"})

    @field_validator("status")
    @classmethod
    def valid_status(cls, value: str) -> str:
        if value not in TASK_STATUSES:
            raise ValueError("Task status must be pending, in_progress, or completed.")
        return value


class TaskRecord(BaseModel):
    id: int
    milestone_id: int
    title: str
    description: str = ""
    assigned_to: int
    assigned_to_name: str = ""
    estimated_hours: Optional[int] = None
    status: str
    completed_at: str = ""
    deadline_status: str = "On Track"
    created_at: str = ""
    updated_at: str = ""


class MilestoneRecord(BaseModel):
    id: int
    title: str
    description: str = ""
    week_number: Optional[int] = None
    start_date: str
    due_date: str
    batch_id: int
    batch_name: str = ""
    team_id: Optional[int] = None
    team_name: str = ""
    status: str
    total_tasks: int = 0
    completed_tasks: int = 0
    completion_percentage: int = 0
    deadline_status: str = "On Track"
    overdue: bool = False
    at_risk: bool = False
    created_at: str = ""
    updated_at: str = ""
    tasks: list[TaskRecord] = Field(default_factory=list)


class MilestoneListResponse(BaseModel):
    milestones: list[MilestoneRecord] = Field(default_factory=list)


class TaskListResponse(BaseModel):
    tasks: list[TaskRecord] = Field(default_factory=list)


class InternPerformanceRecord(BaseModel):
    intern_id: int
    intern_name: str
    completed_tasks: int
    total_tasks: int
    completion_percentage: int
    deadline_status: str
    overdue: bool


class WeeklyProgressRecord(BaseModel):
    week_number: Optional[int] = None
    start_date: str
    due_date: str
    completed_tasks: int
    total_tasks: int
    completion_percentage: int


class MilestoneDashboardResponse(BaseModel):
    total_milestones: int
    open_milestones: int
    closed_milestones: int
    overdue_milestones: int
    completion_percentage: int
    weekly_progress: list[WeeklyProgressRecord] = Field(default_factory=list)
    intern_performance: list[InternPerformanceRecord] = Field(default_factory=list)
