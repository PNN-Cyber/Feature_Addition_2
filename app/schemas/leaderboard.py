"""
Pydantic schemas for the /api/leaderboard router.
"""

from typing import Any

from pydantic import BaseModel, ConfigDict, Field


class TeamMember(BaseModel):
    username: str = Field(
        ...,
        description="GitLab username of the team member.",
        json_schema_extra={"example": "alice_gl"},
    )


class Team(BaseModel):
    team_name: str = Field(
        ...,
        description="Unique team display name.",
        json_schema_extra={"example": "Team Alpha"},
    )
    project_name: str = Field(
        default="",
        description="Associated GitLab project name (informational).",
        json_schema_extra={"example": "tools/my-project"},
    )
    members: list[TeamMember] = Field(
        default_factory=list,
        description="List of team members by GitLab username.",
    )
    scope: str = Field(
        default="all",
        description="'all' = global leaderboard. 'specific' = scoped team.",
        json_schema_extra={"example": "all"},
    )


class LeaderboardAnalyzeRequest(BaseModel):
    teams: list[Team] = Field(..., description="One or more teams to analyse.", min_length=1)
    since: str | None = Field(
        default=None,
        description="ISO 8601 start datetime. Filters GitLab activity from this date.",
        json_schema_extra={"example": "2025-06-01T00:00:00Z"},
    )
    until: str | None = Field(
        default=None,
        description="ISO 8601 end datetime. Filters GitLab activity up to this date.",
        json_schema_extra={"example": "2025-06-30T23:59:59Z"},
    )


class MemberRow(BaseModel):
    username: str = Field(..., json_schema_extra={"example": "alice_gl"})
    status: str = Field(
        ...,
        description="'Success' if data was fetched, 'Error' otherwise.",
        json_schema_extra={"example": "Success"},
    )
    total_commits: int = Field(default=0, json_schema_extra={"example": 14})
    morning_commits: int = Field(
        default=0,
        description="Commits made between 09:00–12:30 IST.",
        json_schema_extra={"example": 8},
    )
    afternoon_commits: int = Field(
        default=0,
        description="Commits made between 14:00–17:00 IST.",
        json_schema_extra={"example": 6},
    )
    mr_created: int = Field(default=0, json_schema_extra={"example": 3})
    mr_merged: int = Field(default=0, json_schema_extra={"example": 2})
    mr_open: int = Field(default=0, json_schema_extra={"example": 1})
    mr_closed: int = Field(default=0, json_schema_extra={"example": 0})
    mr_assigned: int = Field(default=0, json_schema_extra={"example": 1})
    issues_raised: int = Field(default=0, json_schema_extra={"example": 5})
    issues_closed: int = Field(default=0, json_schema_extra={"example": 4})
    issues_assigned: int = Field(default=0, json_schema_extra={"example": 2})
    groups: int = Field(
        default=0,
        description="Number of GitLab groups the user belongs to.",
        json_schema_extra={"example": 2},
    )
    score: int = Field(
        default=0,
        description="Composite score: commits×1 + merged_mrs×5 + total_mrs×2 + closed_issues×3.",
        json_schema_extra={"example": 47},
    )
    error: str | None = Field(default=None, json_schema_extra={"example": None})

    model_config = ConfigDict(extra="allow")


class TeamTotals(BaseModel):
    total_commits: int = Field(default=0, json_schema_extra={"example": 42})
    morning_commits: int = Field(default=0, json_schema_extra={"example": 25})
    afternoon_commits: int = Field(default=0, json_schema_extra={"example": 17})
    mr_created: int = Field(default=0, json_schema_extra={"example": 8})
    mr_merged: int = Field(default=0, json_schema_extra={"example": 6})
    mr_open: int = Field(default=0, json_schema_extra={"example": 2})
    mr_closed: int = Field(default=0, json_schema_extra={"example": 0})
    mr_assigned: int = Field(default=0, json_schema_extra={"example": 3})
    issues_raised: int = Field(default=0, json_schema_extra={"example": 12})
    issues_closed: int = Field(default=0, json_schema_extra={"example": 10})
    issues_assigned: int = Field(default=0, json_schema_extra={"example": 5})
    team_score: int = Field(
        default=0,
        description="Sum of all member scores.",
        json_schema_extra={"example": 152},
    )


class TeamResult(BaseModel):
    team_name: str = Field(..., json_schema_extra={"example": "Team Alpha"})
    project_name: str = Field(..., json_schema_extra={"example": "tools/my-project"})
    members: list[MemberRow]
    totals: TeamTotals


class LeaderboardAnalyzeResponse(BaseModel):
    teams: list[TeamResult]


class TeamsListResponse(BaseModel):
    teams: list[dict[str, Any]]
