from typing import Optional

from pydantic import BaseModel, Field


class BatchPayload(BaseModel):
    name: str = Field(..., description="Display name for the batch.", json_schema_extra={"example": "Summer 2025"})
    start_date: Optional[str] = Field(
        default=None, description="Batch start date (YYYY-MM-DD).", json_schema_extra={"example": "2025-06-01"}
    )
    end_date: Optional[str] = Field(
        default=None, description="Batch end date (YYYY-MM-DD).", json_schema_extra={"example": "2025-08-31"}
    )


class BatchUpdatePayload(BaseModel):
    name: Optional[str] = Field(default=None, json_schema_extra={"example": "Summer 2025 - Updated"})
    start_date: Optional[str] = Field(default=None, json_schema_extra={"example": "2025-06-01"})
    end_date: Optional[str] = Field(default=None, json_schema_extra={"example": "2025-08-31"})


class BatchRecord(BaseModel):
    id: int = Field(..., json_schema_extra={"example": 1})
    name: str = Field(..., json_schema_extra={"example": "Summer 2025"})
    start_date: str = Field(default="", json_schema_extra={"example": "2025-06-01"})
    end_date: str = Field(default="", json_schema_extra={"example": "2025-08-31"})
    team_change_enabled: bool = Field(default=False, json_schema_extra={"example": False})


class BatchListResponse(BaseModel):
    batches: list[BatchRecord]


class BatchToggleTeamChangePayload(BaseModel):
    enabled: bool = Field(
        ...,
        description="Enable or disable team join/create for interns in this batch.",
        json_schema_extra={"example": True},
    )


class CreateMyTeamPayload(BaseModel):
    name: str = Field(
        ...,
        description="Team display name — must be unique across all batches.",
        json_schema_extra={"example": "Team Alpha"},
    )


class TeamPayload(BaseModel):
    name: str = Field(
        ...,
        description="Team display name — must be unique across all batches.",
        json_schema_extra={"example": "Team Alpha"},
    )
    batch_id: int = Field(..., description="ID of the batch this team belongs to.", json_schema_extra={"example": 1})


class TeamUpdatePayload(BaseModel):
    name: Optional[str] = Field(
        default=None, description="New team name.", json_schema_extra={"example": "Team Alpha Renamed"}
    )


class TeamRecord(BaseModel):
    id: int = Field(..., json_schema_extra={"example": 5})
    name: str = Field(..., json_schema_extra={"example": "Team Alpha"})
    batch_id: int = Field(..., json_schema_extra={"example": 1})
    batch_name: str = Field(default="", json_schema_extra={"example": "Summer 2025"})
    start_date: str = Field(default="", json_schema_extra={"example": "2025-06-01"})
    end_date: str = Field(default="", json_schema_extra={"example": "2025-08-31"})
    created_by: Optional[int] = Field(default=None, json_schema_extra={"example": 1})
    member_count: int = Field(default=0, json_schema_extra={"example": 4})
    is_active: bool = Field(default=True, json_schema_extra={"example": True})


class TeamListResponse(BaseModel):
    teams: list[TeamRecord]


class UserRecord(BaseModel):
    id: int = Field(..., json_schema_extra={"example": 12})
    name: str = Field(..., json_schema_extra={"example": "Alice"})
    corpus_username: str = Field(..., json_schema_extra={"example": "alice123"})
    email: str = Field(default="", json_schema_extra={"example": "alice@example.com"})
    institution_id: str = Field(default="", json_schema_extra={"example": "INST001"})
    institution_name: str = Field(default="", json_schema_extra={"example": "ICFAI University"})
    gitlab_username: str = Field(default="", json_schema_extra={"example": "alice_gl"})
    global_username: str = Field(default="", json_schema_extra={"example": "alice_gh"})
    global_email: str = Field(default="", json_schema_extra={"example": "alice@gmail.com"})
    date_of_joining: str = Field(default="", json_schema_extra={"example": "2025-06-01"})
    role: str = Field(..., json_schema_extra={"example": "intern"})
    team_id: Optional[int] = Field(default=None, json_schema_extra={"example": 5})
    team_name: str = Field(default="", json_schema_extra={"example": "Team Alpha"})
    batch_id: Optional[int] = Field(default=None, json_schema_extra={"example": 1})
    batch_name: str = Field(default="", json_schema_extra={"example": "Summer 2025"})
    mentor_batch_ids: list[int] = Field(default_factory=list, json_schema_extra={"example": []})


class UserListResponse(BaseModel):
    users: list[UserRecord]


class UserCreatePayload(BaseModel):
    name: str = Field(..., description="Full name of the user.", json_schema_extra={"example": "Alice"})
    corpus_username: str = Field(
        ..., description="Unique Corpus platform username.", json_schema_extra={"example": "alice123"}
    )
    batch_id: Optional[int] = Field(
        default=None, description="Batch to assign the user to.", json_schema_extra={"example": 1}
    )
    role: str = Field(
        default="intern", description="Role: intern, mentor, or admin.", json_schema_extra={"example": "intern"}
    )
    email: Optional[str] = Field(default=None, json_schema_extra={"example": "alice@example.com"})
    institution_id: Optional[str] = Field(default=None, json_schema_extra={"example": "INST001"})
    institution_name: Optional[str] = Field(default=None, json_schema_extra={"example": "ICFAI University"})
    gitlab_username: Optional[str] = Field(
        default=None,
        description="GitLab username for activity tracking.",
        json_schema_extra={"example": "alice_gl"},
    )
    global_username: Optional[str] = Field(
        default=None,
        description="GitHub/global username for commit matching.",
        json_schema_extra={"example": "alice_gh"},
    )
    global_email: Optional[str] = Field(
        default=None,
        description="Email used in git commits for matching.",
        json_schema_extra={"example": "alice@gmail.com"},
    )
    date_of_joining: Optional[str] = Field(default=None, json_schema_extra={"example": "2025-06-01"})


class UserUpdatePayload(BaseModel):
    name: Optional[str] = Field(default=None, json_schema_extra={"example": "Alice"})
    email: Optional[str] = Field(default=None, json_schema_extra={"example": "alice@example.com"})
    institution_id: Optional[str] = Field(default=None, json_schema_extra={"example": "INST001"})
    institution_name: Optional[str] = Field(default=None, json_schema_extra={"example": "ICFAI University"})
    gitlab_username: Optional[str] = Field(default=None, json_schema_extra={"example": "alice_gl"})
    global_username: Optional[str] = Field(default=None, json_schema_extra={"example": "alice_gh"})
    global_email: Optional[str] = Field(default=None, json_schema_extra={"example": "alice@gmail.com"})
    date_of_joining: Optional[str] = Field(default=None, json_schema_extra={"example": "2025-06-01"})
    batch_id: Optional[int] = Field(default=None, json_schema_extra={"example": 1})
    role: Optional[str] = Field(
        default=None, description="intern, mentor, or admin.", json_schema_extra={"example": "intern"}
    )


class SelfProfileUpdatePayload(BaseModel):
    gitlab_username: Optional[str] = Field(
        default=None, description="Your GitLab username.", json_schema_extra={"example": "alice_gl"}
    )
    global_username: Optional[str] = Field(
        default=None,
        description="Your GitHub or global username.",
        json_schema_extra={"example": "alice_gh"},
    )
    global_email: Optional[str] = Field(
        default=None,
        description="Email used in your git commits.",
        json_schema_extra={"example": "alice@gmail.com"},
    )
    date_of_joining: Optional[str] = Field(default=None, json_schema_extra={"example": "2025-06-01"})


class SetBatchPayload(BaseModel):
    batch_id: int = Field(..., description="ID of the batch to join.", json_schema_extra={"example": 1})


class AddTeamMemberPayload(BaseModel):
    corpus_username: str = Field(
        ..., description="Corpus username of the user to add.", json_schema_extra={"example": "alice123"}
    )


class MentorAccessPayload(BaseModel):
    mentor_id: int = Field(..., json_schema_extra={"example": 3})
    batch_id: int = Field(..., json_schema_extra={"example": 1})


class MentorBulkAccessPayload(BaseModel):
    mentor_id: int = Field(..., json_schema_extra={"example": 3})
    batch_ids: list[int] = Field(..., json_schema_extra={"example": [1, 2, 3]})


class MentorAccessRecord(BaseModel):
    id: int = Field(..., json_schema_extra={"example": 10})
    mentor_id: int = Field(..., json_schema_extra={"example": 3})
    mentor_name: str = Field(default="", json_schema_extra={"example": "Bob Mentor"})
    mentor_username: str = Field(default="", json_schema_extra={"example": "bob123"})
    batch_id: int = Field(..., json_schema_extra={"example": 1})
    batch_name: str = Field(default="", json_schema_extra={"example": "Summer 2025"})


class MentorAccessListResponse(BaseModel):
    assignments: list[MentorAccessRecord]


class MembershipRecord(BaseModel):
    id: int = Field(..., json_schema_extra={"example": 20})
    user_id: int = Field(..., json_schema_extra={"example": 12})
    user_name: str = Field(default="", json_schema_extra={"example": "Alice"})
    user_corpus_username: str = Field(default="", json_schema_extra={"example": "alice123"})
    team_id: int = Field(..., json_schema_extra={"example": 5})
    team_name: str = Field(default="", json_schema_extra={"example": "Team Alpha"})
    joined_at: str = Field(..., json_schema_extra={"example": "2025-06-01T10:00:00"})
    left_at: str = Field(default="", json_schema_extra={"example": ""})


class TeamDetailRecord(TeamRecord):
    users: list[UserRecord] = Field(default_factory=list)
    history: list[MembershipRecord] = Field(default_factory=list)


class SelectorTreeResponse(BaseModel):
    batches: list[BatchRecord] = Field(default_factory=list)
    teams: list[TeamRecord] = Field(default_factory=list)
    users: list[UserRecord] = Field(default_factory=list)


class MentorGroupPayload(BaseModel):
    name: str = Field(
        ...,
        max_length=50,
        description="Group name, unique per mentor per batch.",
        json_schema_extra={"example": "Frontend Squad"},
    )
    batch_id: int = Field(..., description="Batch this group belongs to.", json_schema_extra={"example": 1})
    intern_ids: list[int] = Field(
        ..., description="At least one intern ID required.", json_schema_extra={"example": [10, 11, 12]}
    )
    mentor_id: Optional[int] = Field(
        default=None,
        description="Admin only: create this group on behalf of the specified mentor.",
        json_schema_extra={"example": 5},
    )


class MentorGroupUpdatePayload(BaseModel):
    name: Optional[str] = Field(default=None, max_length=50, json_schema_extra={"example": "Frontend Squad Renamed"})
    intern_ids: Optional[list[int]] = Field(default=None, json_schema_extra={"example": [10, 11, 13]})


class MentorGroupRecord(BaseModel):
    id: int = Field(..., json_schema_extra={"example": 1})
    name: str = Field(..., json_schema_extra={"example": "Frontend Squad"})
    mentor_id: int = Field(..., json_schema_extra={"example": 3})
    mentor_name: str = Field(default="", json_schema_extra={"example": "Bob Mentor"})
    mentor_username: str = Field(default="", json_schema_extra={"example": "bob123"})
    batch_id: int = Field(..., json_schema_extra={"example": 1})
    batch_name: str = Field(default="", json_schema_extra={"example": "Summer 2025"})
    created_at: str = Field(..., json_schema_extra={"example": "2026-06-01"})
    intern_ids: list[int] = Field(default_factory=list, json_schema_extra={"example": [10, 11, 12]})
    interns: list[UserRecord] = Field(default_factory=list)


class MentorGroupListResponse(BaseModel):
    groups: list[MentorGroupRecord] = Field(default_factory=list)


class BulkImportSkippedItem(BaseModel):
    row: int = Field(..., description="Row number in the CSV.", json_schema_extra={"example": 3})
    corpus_username: str = Field(
        ..., description="The username from the CSV.", json_schema_extra={"example": "alice123"}
    )
    reason: str = Field(
        ..., description="Why this entry was skipped.", json_schema_extra={"example": "User is not an intern."}
    )


class MentorGroupBulkImportResponse(BaseModel):
    group: MentorGroupRecord | None = Field(
        default=None, description="The created group, if any valid interns were found."
    )
    imported: int = Field(0, description="Number of interns successfully imported.", json_schema_extra={"example": 5})
    not_found: list[str] = Field(
        default_factory=list,
        description="Corpus usernames from the CSV that do not exist in the database.",
        json_schema_extra={"example": ["unknown_user1", "unknown_user2"]},
    )
    skipped: list[BulkImportSkippedItem] = Field(
        default_factory=list,
        description="Rows that were skipped with reasons (wrong role, wrong batch, etc.).",
    )


class FacultyAssignmentPayload(BaseModel):
    intern_id: int = Field(..., description="ID of the intern to assign.", json_schema_extra={"example": 12})
    faculty_id: int = Field(..., description="ID of the faculty member to assign.", json_schema_extra={"example": 5})


class FacultyInternRecord(BaseModel):
    id: int = Field(..., json_schema_extra={"example": 12})
    name: str = Field(..., json_schema_extra={"example": "Alice"})
    corpus_username: str = Field(..., json_schema_extra={"example": "alice123"})
    email: str = Field(default="", json_schema_extra={"example": "alice@example.com"})
    institution_id: str = Field(default="", json_schema_extra={"example": "INST001"})
    institution_name: str = Field(default="", json_schema_extra={"example": "ICFAI University"})
    gitlab_username: str = Field(default="", json_schema_extra={"example": "alice_gl"})
    global_username: str = Field(default="", json_schema_extra={"example": "alice_gh"})
    global_email: str = Field(default="", json_schema_extra={"example": "alice@gmail.com"})
    date_of_joining: str = Field(default="", json_schema_extra={"example": "2025-06-01"})
    role: str = Field(..., json_schema_extra={"example": "intern"})
    team_id: Optional[int] = Field(default=None, json_schema_extra={"example": 5})
    team_name: str = Field(default="", json_schema_extra={"example": "Team Alpha"})
    batch_id: Optional[int] = Field(default=None, json_schema_extra={"example": 1})
    batch_name: str = Field(default="", json_schema_extra={"example": "Summer 2025"})
    mentor_batch_ids: list[int] = Field(default_factory=list, json_schema_extra={"example": []})
    faculty_id: Optional[int] = Field(default=None, json_schema_extra={"example": 5})


class FacultyWorklogApprovalPayload(BaseModel):
    intern_id: int = Field(..., description="ID of the intern.", json_schema_extra={"example": 12})
    week_start_date: str = Field(
        ..., description="ISO week start date (YYYY-MM-DD, Monday).", json_schema_extra={"example": "2026-06-01"}
    )


class FacultyWorklogRejectPayload(BaseModel):
    intern_id: int = Field(..., description="ID of the intern.", json_schema_extra={"example": 12})
    week_start_date: str = Field(
        ..., description="ISO week start date (YYYY-MM-DD, Monday).", json_schema_extra={"example": "2026-06-01"}
    )
    comments: Optional[str] = Field(
        default=None, description="Reason for rejection.", json_schema_extra={"example": "Missing daily submissions"}
    )


class FacultyWorklogApprovalRecord(BaseModel):
    id: int = Field(..., json_schema_extra={"example": 1})
    user_id: int = Field(..., json_schema_extra={"example": 12})
    week_start_date: str = Field(..., json_schema_extra={"example": "2026-06-01"})
    approved_by: Optional[int] = Field(default=None, json_schema_extra={"example": 5})
    status: str = Field(..., json_schema_extra={"example": "approved"})
    comments: str = Field(default="", json_schema_extra={"example": "Missing submissions"})
    approved_at: Optional[str] = Field(default=None, json_schema_extra={"example": "2026-06-05T10:00:00"})
