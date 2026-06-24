from typing import Optional

from pydantic import BaseModel, Field


class BatchPayload(BaseModel):
    # pyrefly: ignore [no-matching-overload]
    name: str = Field(..., description="Display name for the batch.", example="Summer 2025")
    # pyrefly: ignore [no-matching-overload]
    start_date: Optional[str] = Field(default=None, description="Batch start date (YYYY-MM-DD).", example="2025-06-01")
    # pyrefly: ignore [no-matching-overload]
    end_date: Optional[str] = Field(default=None, description="Batch end date (YYYY-MM-DD).", example="2025-08-31")


class BatchUpdatePayload(BaseModel):
    # pyrefly: ignore [no-matching-overload]
    name: Optional[str] = Field(default=None, example="Summer 2025 - Updated")
    # pyrefly: ignore [no-matching-overload]
    start_date: Optional[str] = Field(default=None, example="2025-06-01")
    # pyrefly: ignore [no-matching-overload]
    end_date: Optional[str] = Field(default=None, example="2025-08-31")


class BatchRecord(BaseModel):
    # pyrefly: ignore [no-matching-overload]
    id: int = Field(..., example=1)
    # pyrefly: ignore [no-matching-overload]
    name: str = Field(..., example="Summer 2025")
    # pyrefly: ignore [no-matching-overload]
    start_date: str = Field(default="", example="2025-06-01")
    # pyrefly: ignore [no-matching-overload]
    end_date: str = Field(default="", example="2025-08-31")
    # pyrefly: ignore [no-matching-overload]
    team_change_enabled: bool = Field(default=False, example=False)


class BatchListResponse(BaseModel):
    batches: list[BatchRecord]


class BatchToggleTeamChangePayload(BaseModel):
    # pyrefly: ignore [no-matching-overload]
    enabled: bool = Field(
        ..., description="Enable or disable team join/create for interns in this batch.", example=True
    )


class CreateMyTeamPayload(BaseModel):
    # pyrefly: ignore [no-matching-overload]
    name: str = Field(..., description="Team display name — must be unique across all batches.", example="Team Alpha")


class TeamPayload(BaseModel):
    # pyrefly: ignore [no-matching-overload]
    name: str = Field(..., description="Team display name — must be unique across all batches.", example="Team Alpha")
    # pyrefly: ignore [no-matching-overload]
    batch_id: int = Field(..., description="ID of the batch this team belongs to.", example=1)


class TeamUpdatePayload(BaseModel):
    # pyrefly: ignore [no-matching-overload]
    name: Optional[str] = Field(default=None, description="New team name.", example="Team Alpha Renamed")


class TeamRecord(BaseModel):
    # pyrefly: ignore [no-matching-overload]
    id: int = Field(..., example=5)
    # pyrefly: ignore [no-matching-overload]
    name: str = Field(..., example="Team Alpha")
    # pyrefly: ignore [no-matching-overload]
    batch_id: int = Field(..., example=1)
    # pyrefly: ignore [no-matching-overload]
    batch_name: str = Field(default="", example="Summer 2025")
    # pyrefly: ignore [no-matching-overload]
    start_date: str = Field(default="", example="2025-06-01")
    # pyrefly: ignore [no-matching-overload]
    end_date: str = Field(default="", example="2025-08-31")
    # pyrefly: ignore [no-matching-overload]
    created_by: Optional[int] = Field(default=None, example=1)
    # pyrefly: ignore [no-matching-overload]
    member_count: int = Field(default=0, example=4)
    # pyrefly: ignore [no-matching-overload]
    is_active: bool = Field(default=True, example=True)


class TeamListResponse(BaseModel):
    teams: list[TeamRecord]


class UserRecord(BaseModel):
    # pyrefly: ignore [no-matching-overload]
    id: int = Field(..., example=12)
    # pyrefly: ignore [no-matching-overload]
    name: str = Field(..., example="Alice")
    # pyrefly: ignore [no-matching-overload]
    corpus_username: str = Field(..., example="alice123")
    # pyrefly: ignore [no-matching-overload]
    email: str = Field(default="", example="alice@example.com")
    # pyrefly: ignore [no-matching-overload]
    institution_id: str = Field(default="", example="INST001")
    # pyrefly: ignore [no-matching-overload]
    institution_name: str = Field(default="", example="ICFAI University")
    # pyrefly: ignore [no-matching-overload]
    gitlab_username: str = Field(default="", example="alice_gl")
    # pyrefly: ignore [no-matching-overload]
    global_username: str = Field(default="", example="alice_gh")
    # pyrefly: ignore [no-matching-overload]
    global_email: str = Field(default="", example="alice@gmail.com")
    # pyrefly: ignore [no-matching-overload]
    date_of_joining: str = Field(default="", example="2025-06-01")
    # pyrefly: ignore [no-matching-overload]
    role: str = Field(..., example="intern")
    # pyrefly: ignore [no-matching-overload]
    team_id: Optional[int] = Field(default=None, example=5)
    # pyrefly: ignore [no-matching-overload]
    team_name: str = Field(default="", example="Team Alpha")
    # pyrefly: ignore [no-matching-overload]
    batch_id: Optional[int] = Field(default=None, example=1)
    # pyrefly: ignore [no-matching-overload]
    batch_name: str = Field(default="", example="Summer 2025")
    # pyrefly: ignore [no-matching-overload]
    mentor_batch_ids: list[int] = Field(default_factory=list, example=[])


class UserListResponse(BaseModel):
    users: list[UserRecord]


class UserCreatePayload(BaseModel):
    # pyrefly: ignore [no-matching-overload]
    name: str = Field(..., description="Full name of the user.", example="Alice")
    # pyrefly: ignore [no-matching-overload]
    corpus_username: str = Field(..., description="Unique Corpus platform username.", example="alice123")
    # pyrefly: ignore [no-matching-overload]
    batch_id: Optional[int] = Field(default=None, description="Batch to assign the user to.", example=1)
    # pyrefly: ignore [no-matching-overload]
    role: str = Field(default="intern", description="Role: intern, mentor, or admin.", example="intern")
    # pyrefly: ignore [no-matching-overload]
    email: Optional[str] = Field(default=None, example="alice@example.com")
    # pyrefly: ignore [no-matching-overload]
    institution_id: Optional[str] = Field(default=None, example="INST001")
    # pyrefly: ignore [no-matching-overload]
    institution_name: Optional[str] = Field(default=None, example="ICFAI University")
    # pyrefly: ignore [no-matching-overload]
    gitlab_username: Optional[str] = Field(
        default=None, description="GitLab username for activity tracking.", example="alice_gl"
    )
    # pyrefly: ignore [no-matching-overload]
    global_username: Optional[str] = Field(
        default=None, description="GitHub/global username for commit matching.", example="alice_gh"
    )
    # pyrefly: ignore [no-matching-overload]
    global_email: Optional[str] = Field(
        default=None, description="Email used in git commits for matching.", example="alice@gmail.com"
    )
    # pyrefly: ignore [no-matching-overload]
    date_of_joining: Optional[str] = Field(default=None, example="2025-06-01")


class UserUpdatePayload(BaseModel):
    # pyrefly: ignore [no-matching-overload]
    name: Optional[str] = Field(default=None, example="Alice")
    # pyrefly: ignore [no-matching-overload]
    email: Optional[str] = Field(default=None, example="alice@example.com")
    # pyrefly: ignore [no-matching-overload]
    institution_id: Optional[str] = Field(default=None, example="INST001")
    # pyrefly: ignore [no-matching-overload]
    institution_name: Optional[str] = Field(default=None, example="ICFAI University")
    # pyrefly: ignore [no-matching-overload]
    gitlab_username: Optional[str] = Field(default=None, example="alice_gl")
    # pyrefly: ignore [no-matching-overload]
    global_username: Optional[str] = Field(default=None, example="alice_gh")
    # pyrefly: ignore [no-matching-overload]
    global_email: Optional[str] = Field(default=None, example="alice@gmail.com")
    # pyrefly: ignore [no-matching-overload]
    date_of_joining: Optional[str] = Field(default=None, example="2025-06-01")
    # pyrefly: ignore [no-matching-overload]
    batch_id: Optional[int] = Field(default=None, example=1)
    # pyrefly: ignore [no-matching-overload]
    team_id: Optional[int] = Field(default=None, example=5)
    # pyrefly: ignore [no-matching-overload]
    role: Optional[str] = Field(default=None, description="intern, mentor, or admin.", example="intern")


class SelfProfileUpdatePayload(BaseModel):
    # pyrefly: ignore [no-matching-overload]
    gitlab_username: Optional[str] = Field(default=None, description="Your GitLab username.", example="alice_gl")
    # pyrefly: ignore [no-matching-overload]
    global_username: Optional[str] = Field(
        default=None, description="Your GitHub or global username.", example="alice_gh"
    )
    # pyrefly: ignore [no-matching-overload]
    global_email: Optional[str] = Field(
        default=None, description="Email used in your git commits.", example="alice@gmail.com"
    )
    # pyrefly: ignore [no-matching-overload]
    date_of_joining: Optional[str] = Field(default=None, example="2025-06-01")


class SetBatchPayload(BaseModel):
    # pyrefly: ignore [no-matching-overload]
    batch_id: int = Field(..., description="ID of the batch to join.", example=1)


class AddTeamMemberPayload(BaseModel):
    # pyrefly: ignore [no-matching-overload]
    corpus_username: str = Field(..., description="Corpus username of the user to add.", example="alice123")


class MentorAccessPayload(BaseModel):
    # pyrefly: ignore [no-matching-overload]
    mentor_id: int = Field(..., example=3)
    # pyrefly: ignore [no-matching-overload]
    batch_id: int = Field(..., example=1)


class MentorBulkAccessPayload(BaseModel):
    # pyrefly: ignore [no-matching-overload]
    mentor_id: int = Field(..., example=3)
    # pyrefly: ignore [no-matching-overload]
    batch_ids: list[int] = Field(..., example=[1, 2, 3])


class MentorAccessRecord(BaseModel):
    # pyrefly: ignore [no-matching-overload]
    id: int = Field(..., example=10)
    # pyrefly: ignore [no-matching-overload]
    mentor_id: int = Field(..., example=3)
    # pyrefly: ignore [no-matching-overload]
    mentor_name: str = Field(default="", example="Bob Mentor")
    # pyrefly: ignore [no-matching-overload]
    mentor_username: str = Field(default="", example="bob123")
    # pyrefly: ignore [no-matching-overload]
    batch_id: int = Field(..., example=1)
    # pyrefly: ignore [no-matching-overload]
    batch_name: str = Field(default="", example="Summer 2025")


class MentorAccessListResponse(BaseModel):
    assignments: list[MentorAccessRecord]


class MembershipRecord(BaseModel):
    # pyrefly: ignore [no-matching-overload]
    id: int = Field(..., example=20)
    # pyrefly: ignore [no-matching-overload]
    user_id: int = Field(..., example=12)
    # pyrefly: ignore [no-matching-overload]
    user_name: str = Field(default="", example="Alice")
    # pyrefly: ignore [no-matching-overload]
    user_corpus_username: str = Field(default="", example="alice123")
    # pyrefly: ignore [no-matching-overload]
    team_id: int = Field(..., example=5)
    # pyrefly: ignore [no-matching-overload]
    team_name: str = Field(default="", example="Team Alpha")
    # pyrefly: ignore [no-matching-overload]
    joined_at: str = Field(..., example="2025-06-01T10:00:00")
    # pyrefly: ignore [no-matching-overload]
    left_at: str = Field(default="", example="")


class TeamDetailRecord(TeamRecord):
    users: list[UserRecord] = Field(default_factory=list)
    history: list[MembershipRecord] = Field(default_factory=list)


class SelectorTreeResponse(BaseModel):
    batches: list[BatchRecord] = Field(default_factory=list)
    teams: list[TeamRecord] = Field(default_factory=list)
    users: list[UserRecord] = Field(default_factory=list)
