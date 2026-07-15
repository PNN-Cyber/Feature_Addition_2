from typing import Optional

from pydantic import BaseModel, Field


class StudentCoordinatorPayload(BaseModel):
    user_id: int = Field(..., json_schema_extra={"example": 12})
    batch_id: int = Field(..., json_schema_extra={"example": 1})


class StudentCoordinatorRecord(BaseModel):
    id: int
    user_id: int
    user_name: str = ""
    user_corpus_username: str = ""
    batch_id: int
    batch_name: str = ""
    assigned_by: Optional[int] = None
    assigned_by_name: str = ""
    assigned_at: str = ""
    revoked_at: str = ""
    is_active: bool = True


class StudentCoordinatorListResponse(BaseModel):
    coordinators: list[StudentCoordinatorRecord] = Field(default_factory=list)


class StudentCoordinatorSummaryCounts(BaseModel):
    intern_count: int = 0
    team_count: int = 0
    active_student_coordinator_count: int = 0


class StudentCoordinatorOnboardingSummary(BaseModel):
    gitlab_profile_completed: int = 0
    gitlab_profile_pending: int = 0
    global_profile_completed: int = 0
    global_profile_pending: int = 0
    joining_date_completed: int = 0
    joining_date_pending: int = 0
    team_assigned: int = 0
    team_unassigned: int = 0


class StudentCoordinatorBatchSummary(BaseModel):
    batch_id: int
    batch_name: str = ""
    summary: StudentCoordinatorSummaryCounts
    onboarding: StudentCoordinatorOnboardingSummary
