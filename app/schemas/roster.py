from typing import Optional

from pydantic import BaseModel, Field


class BatchPayload(BaseModel):
    name: str = Field(..., description="Display name for the batch.", example="Summer 2025")
    start_date: Optional[str] = Field(default=None, description="Batch start date (YYYY-MM-DD).", example="2025-06-01")
    end_date: Optional[str] = Field(default=None, description="Batch end date (YYYY-MM-DD).", example="2025-08-31")


class BatchUpdatePayload(BaseModel):
    name: Optional[str] = Field(default=None, example="Summer 2025 - Updated")
    start_date: Optional[str] = Field(default=None, example="2025-06-01")
    end_date: Optional[str] = Field(default=None, example="2025-08-31")


class BatchRecord(BaseModel):
    id: int = Field(..., example=1)
    name: str = Field(..., example="Summer 2025")
    start_date: str = Field(default="", example="2025-06-01")
    end_date: str = Field(default="", example="2025-08-31")


class BatchListResponse(BaseModel):
    batches: list[BatchRecord]


class TeamPayload(BaseModel):
    name: str = Field(..., description="Team display name — must be unique across all batches.", example="Team Alpha")
    batch_id: int = Field(..., description="ID of the batch this team belongs to.", example=1)


class TeamUpdatePayload(BaseModel):
    name: Optional[str] = Field(default=None, description="New team name.", example="Team Alpha Renamed")


class TeamRecord(BaseModel):
    id: int = Field(..., example=5)
    name: str = Field(..., example="Team Alpha")
    batch_id: int = Field(..., example=1)
    batch_name: str = Field(default="", example="Summer 2025")
    start_date: str = Field(default="", example="2025-06-01")
    end_date: str = Field(default="", example="2025-08-31")
    created_by: Optional[int] = Field(default=None, example=1)
    member_count: int = Field(default=0, example=4)
    is_active: bool = Field(default=True, example=True)


class TeamListResponse(BaseModel):
    teams: list[TeamRecord]


class UserRecord(BaseModel):
    id: int = Field(..., example=12)
    name: str = Field(..., example="Alice")
    corpus_username: str = Field(..., example="alice123")
    email: str = Field(default="", example="alice@example.com")
    institution_id: str = Field(default="", example="INST001")
    institution_name: str = Field(default="", example="ICFAI University")
    gitlab_username: str = Field(default="", example="alice_gl")
    global_username: str = Field(default="", example="alice_gh")
    global_email: str = Field(default="", example="alice@gmail.com")
    date_of_joining: str = Field(default="", example="2025-06-01")
    role: str = Field(..., example="intern")
    team_id: Optional[int] = Field(default=None, example=5)
    team_name: str = Field(default="", example="Team Alpha")
    batch_id: Optional[int] = Field(default=None, example=1)
    batch_name: str = Field(default="", example="Summer 2025")
    mentor_batch_ids: list[int] = Field(default_factory=list, example=[])


class UserListResponse(BaseModel):
    users: list[UserRecord]


class UserCreatePayload(BaseModel):
    name: str = Field(..., description="Full name of the user.", example="Alice")
    corpus_username: str = Field(..., description="Unique Corpus platform username.", example="alice123")
    batch_id: Optional[int] = Field(default=None, description="Batch to assign the user to.", example=1)
    role: str = Field(default="intern", description="Role: intern, mentor, or admin.", example="intern")
    email: Optional[str] = Field(default=None, example="alice@example.com")
    institution_id: Optional[str] = Field(default=None, example="INST001")
    institution_name: Optional[str] = Field(default=None, example="ICFAI University")
    gitlab_username: Optional[str] = Field(
        default=None, description="GitLab username for activity tracking.", example="alice_gl"
    )
    global_username: Optional[str] = Field(
        default=None, description="GitHub/global username for commit matching.", example="alice_gh"
    )
    global_email: Optional[str] = Field(
        default=None, description="Email used in git commits for matching.", example="alice@gmail.com"
    )
    date_of_joining: Optional[str] = Field(default=None, example="2025-06-01")


class UserUpdatePayload(BaseModel):
    gitlab_username: Optional[str] = Field(default=None, example="alice_gl")
    global_username: Optional[str] = Field(default=None, example="alice_gh")
    global_email: Optional[str] = Field(default=None, example="alice@gmail.com")
    date_of_joining: Optional[str] = Field(default=None, example="2025-06-01")
    batch_id: Optional[int] = Field(default=None, example=1)
    team_id: Optional[int] = Field(default=None, example=5)
    role: Optional[str] = Field(default=None, description="intern, mentor, or admin.", example="intern")


class SelfProfileUpdatePayload(BaseModel):
    gitlab_username: Optional[str] = Field(default=None, description="Your GitLab username.", example="alice_gl")
    global_username: Optional[str] = Field(
        default=None, description="Your GitHub or global username.", example="alice_gh"
    )
    global_email: Optional[str] = Field(
        default=None, description="Email used in your git commits.", example="alice@gmail.com"
    )
    date_of_joining: Optional[str] = Field(default=None, example="2025-06-01")


class SetBatchPayload(BaseModel):
    batch_id: int = Field(..., description="ID of the batch to join.", example=1)


class AddTeamMemberPayload(BaseModel):
    corpus_username: str = Field(..., description="Corpus username of the user to add.", example="alice123")


class MentorAccessPayload(BaseModel):
    mentor_id: int = Field(..., example=3)
    batch_id: int = Field(..., example=1)


class MentorAccessRecord(BaseModel):
    id: int = Field(..., example=10)
    mentor_id: int = Field(..., example=3)
    mentor_name: str = Field(default="", example="Bob Mentor")
    mentor_username: str = Field(default="", example="bob123")
    batch_id: int = Field(..., example=1)
    batch_name: str = Field(default="", example="Summer 2025")


class MentorAccessListResponse(BaseModel):
    assignments: list[MentorAccessRecord]


class MembershipRecord(BaseModel):
    id: int = Field(..., example=20)
    user_id: int = Field(..., example=12)
    team_id: int = Field(..., example=5)
    team_name: str = Field(default="", example="Team Alpha")
    joined_at: str = Field(..., example="2025-06-01T10:00:00")
    left_at: str = Field(default="", example="")


class TeamDetailRecord(TeamRecord):
    users: list[UserRecord] = Field(default_factory=list)
    history: list[MembershipRecord] = Field(default_factory=list)


class SelectorTreeResponse(BaseModel):
    batches: list[BatchRecord] = Field(default_factory=list)
    teams: list[TeamRecord] = Field(default_factory=list)
    users: list[UserRecord] = Field(default_factory=list)
