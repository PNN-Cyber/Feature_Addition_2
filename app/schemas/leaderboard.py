"""
Pydantic schemas for the /api/leaderboard router.
"""

from typing import Any, Dict, List, Optional

from pydantic import BaseModel, Field


class TeamMember(BaseModel):
    # pyrefly: ignore [no-matching-overload]
    username: str = Field(
        ..., description="GitLab username of the team member.", json_schema_extra={"example": "alice_gl"}
    )


class Team(BaseModel):
    # pyrefly: ignore [no-matching-overload]
    team_name: str = Field(..., description="Unique team display name.", json_schema_extra={"example": "Team Alpha"})
    # pyrefly: ignore [no-matching-overload]
    project_name: str = Field(
        default="",
        description="Associated GitLab project name (informational).",
        json_schema_extra={"example": "tools/my-project"},
    )
    members: List[TeamMember] = Field(default=[], description="List of team members by GitLab username.")
    # pyrefly: ignore [no-matching-overload]
    scope: str = Field(
        default="all",
        description="'all' = global leaderboard. 'specific' = scoped team.",
        json_schema_extra={"example": "all"},
    )


class LeaderboardAnalyzeRequest(BaseModel):
    teams: List[Team] = Field(..., description="One or more teams to analyse.", min_length=1)
    # pyrefly: ignore [no-matching-overload]
    since: Optional[str] = Field(
        default=None,
        description="ISO 8601 start datetime. Filters GitLab activity from this date.",
        json_schema_extra={"example": "2025-06-01T00:00:00Z"},
    )
    # pyrefly: ignore [no-matching-overload]
    until: Optional[str] = Field(
        default=None,
        description="ISO 8601 end datetime. Filters GitLab activity up to this date.",
        json_schema_extra={"example": "2025-06-30T23:59:59Z"},
    )


class MemberRow(BaseModel):
    # pyrefly: ignore [no-matching-overload]
    username: str = Field(..., json_schema_extra={"example": "alice_gl"})
    # pyrefly: ignore [no-matching-overload]
    status: str = Field(
        ..., description="'Success' if data was fetched, 'Error' otherwise.", json_schema_extra={"example": "Success"}
    )
    # pyrefly: ignore [no-matching-overload]
    total_commits: int = Field(default=0, json_schema_extra={"example": 14})
    # pyrefly: ignore [no-matching-overload]
    morning_commits: int = Field(
        default=0, description="Commits made between 09:00–12:30 IST.", json_schema_extra={"example": 8}
    )
    # pyrefly: ignore [no-matching-overload]
    afternoon_commits: int = Field(
        default=0, description="Commits made between 14:00–17:00 IST.", json_schema_extra={"example": 6}
    )
    # pyrefly: ignore [no-matching-overload]
    mr_created: int = Field(default=0, json_schema_extra={"example": 3})
    # pyrefly: ignore [no-matching-overload]
    mr_merged: int = Field(default=0, json_schema_extra={"example": 2})
    # pyrefly: ignore [no-matching-overload]
    mr_open: int = Field(default=0, json_schema_extra={"example": 1})
    # pyrefly: ignore [no-matching-overload]
    mr_closed: int = Field(default=0, json_schema_extra={"example": 0})
    # pyrefly: ignore [no-matching-overload]
    mr_assigned: int = Field(default=0, json_schema_extra={"example": 1})
    # pyrefly: ignore [no-matching-overload]
    issues_raised: int = Field(default=0, json_schema_extra={"example": 5})
    # pyrefly: ignore [no-matching-overload]
    issues_closed: int = Field(default=0, json_schema_extra={"example": 4})
    # pyrefly: ignore [no-matching-overload]
    issues_assigned: int = Field(default=0, json_schema_extra={"example": 2})
    # pyrefly: ignore [no-matching-overload]
    groups: int = Field(
        default=0, description="Number of GitLab groups the user belongs to.", json_schema_extra={"example": 2}
    )
    # pyrefly: ignore [no-matching-overload]
    score: int = Field(
        default=0,
        description="Composite score: commits×1 + merged_mrs×5 + total_mrs×2 + closed_issues×3.",
        json_schema_extra={"example": 47},
    )
    # pyrefly: ignore [no-matching-overload]
    error: Optional[str] = Field(default=None, json_schema_extra={"example": None})

    model_config = {"extra": "allow"}


class TeamTotals(BaseModel):
    # pyrefly: ignore [no-matching-overload]
    total_commits: int = Field(default=0, json_schema_extra={"example": 42})
    # pyrefly: ignore [no-matching-overload]
    morning_commits: int = Field(default=0, json_schema_extra={"example": 25})
    # pyrefly: ignore [no-matching-overload]
    afternoon_commits: int = Field(default=0, json_schema_extra={"example": 17})
    # pyrefly: ignore [no-matching-overload]
    mr_created: int = Field(default=0, json_schema_extra={"example": 8})
    # pyrefly: ignore [no-matching-overload]
    mr_merged: int = Field(default=0, json_schema_extra={"example": 6})
    # pyrefly: ignore [no-matching-overload]
    mr_open: int = Field(default=0, json_schema_extra={"example": 2})
    # pyrefly: ignore [no-matching-overload]
    mr_closed: int = Field(default=0, json_schema_extra={"example": 0})
    # pyrefly: ignore [no-matching-overload]
    mr_assigned: int = Field(default=0, json_schema_extra={"example": 3})
    # pyrefly: ignore [no-matching-overload]
    issues_raised: int = Field(default=0, json_schema_extra={"example": 12})
    # pyrefly: ignore [no-matching-overload]
    issues_closed: int = Field(default=0, json_schema_extra={"example": 10})
    # pyrefly: ignore [no-matching-overload]
    issues_assigned: int = Field(default=0, json_schema_extra={"example": 5})
    # pyrefly: ignore [no-matching-overload]
    team_score: int = Field(default=0, description="Sum of all member scores.", json_schema_extra={"example": 152})


class TeamResult(BaseModel):
    # pyrefly: ignore [no-matching-overload]
    team_name: str = Field(..., json_schema_extra={"example": "Team Alpha"})
    # pyrefly: ignore [no-matching-overload]
    project_name: str = Field(..., json_schema_extra={"example": "tools/my-project"})
    members: List[MemberRow]
    totals: TeamTotals


class LeaderboardAnalyzeResponse(BaseModel):
    teams: List[TeamResult]


class TeamsListResponse(BaseModel):
    teams: List[Dict[str, Any]]
