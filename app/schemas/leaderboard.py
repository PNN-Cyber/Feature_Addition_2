"""
Pydantic schemas for the /api/leaderboard router.
"""

from typing import Any, Dict, List, Optional

from pydantic import BaseModel, Field


class TeamMember(BaseModel):
    # pyrefly: ignore [no-matching-overload]
    username: str = Field(..., description="GitLab username of the team member.", example="alice_gl")


class Team(BaseModel):
    # pyrefly: ignore [no-matching-overload]
    team_name: str = Field(..., description="Unique team display name.", example="Team Alpha")
    # pyrefly: ignore [no-matching-overload]
    project_name: str = Field(
        default="", description="Associated GitLab project name (informational).", example="tools/my-project"
    )
    members: List[TeamMember] = Field(default=[], description="List of team members by GitLab username.")
    # pyrefly: ignore [no-matching-overload]
    scope: str = Field(
        default="all", description="'all' = global leaderboard. 'specific' = scoped team.", example="all"
    )


class LeaderboardAnalyzeRequest(BaseModel):
    teams: List[Team] = Field(..., description="One or more teams to analyse.", min_length=1)
    # pyrefly: ignore [no-matching-overload]
    since: Optional[str] = Field(
        default=None,
        description="ISO 8601 start datetime. Filters GitLab activity from this date.",
        example="2025-06-01T00:00:00Z",
    )
    # pyrefly: ignore [no-matching-overload]
    until: Optional[str] = Field(
        default=None,
        description="ISO 8601 end datetime. Filters GitLab activity up to this date.",
        example="2025-06-30T23:59:59Z",
    )


class MemberRow(BaseModel):
    # pyrefly: ignore [no-matching-overload]
    username: str = Field(..., example="alice_gl")
    # pyrefly: ignore [no-matching-overload]
    status: str = Field(..., description="'Success' if data was fetched, 'Error' otherwise.", example="Success")
    # pyrefly: ignore [no-matching-overload]
    total_commits: int = Field(default=0, example=14)
    # pyrefly: ignore [no-matching-overload]
    morning_commits: int = Field(default=0, description="Commits made between 09:00–12:30 IST.", example=8)
    # pyrefly: ignore [no-matching-overload]
    afternoon_commits: int = Field(default=0, description="Commits made between 14:00–17:00 IST.", example=6)
    # pyrefly: ignore [no-matching-overload]
    mr_created: int = Field(default=0, example=3)
    # pyrefly: ignore [no-matching-overload]
    mr_merged: int = Field(default=0, example=2)
    # pyrefly: ignore [no-matching-overload]
    mr_open: int = Field(default=0, example=1)
    # pyrefly: ignore [no-matching-overload]
    mr_closed: int = Field(default=0, example=0)
    # pyrefly: ignore [no-matching-overload]
    mr_assigned: int = Field(default=0, example=1)
    # pyrefly: ignore [no-matching-overload]
    issues_raised: int = Field(default=0, example=5)
    # pyrefly: ignore [no-matching-overload]
    issues_closed: int = Field(default=0, example=4)
    # pyrefly: ignore [no-matching-overload]
    issues_assigned: int = Field(default=0, example=2)
    # pyrefly: ignore [no-matching-overload]
    groups: int = Field(default=0, description="Number of GitLab groups the user belongs to.", example=2)
    ehrs_volunteer_sessions: int = Field(default=0, description="Attended EHRS medical-camp volunteer sessions.")
    ehrs_volunteer_badges: int = Field(default=0, description="Volunteer badges earned in EHRS.")
    org_activity_sources: List[str] = Field(default=[], description="Org activity sources with evidence.")
    org_activity_count: int = Field(default=0, description="Count of org activity sources with evidence.")
    contribution_breadth: int = Field(default=0, description="Contribution-breadth org-activity indicator.")
    ehrs_identity_warning: Optional[str] = Field(default=None)
    # pyrefly: ignore [no-matching-overload]
    score: int = Field(
        default=0, description="Composite score: commits×1 + merged_mrs×5 + total_mrs×2 + closed_issues×3.", example=47
    )
    # pyrefly: ignore [no-matching-overload]
    error: Optional[str] = Field(default=None, example=None)

    class Config:
        extra = "allow"


class TeamTotals(BaseModel):
    # pyrefly: ignore [no-matching-overload]
    total_commits: int = Field(default=0, example=42)
    # pyrefly: ignore [no-matching-overload]
    morning_commits: int = Field(default=0, example=25)
    # pyrefly: ignore [no-matching-overload]
    afternoon_commits: int = Field(default=0, example=17)
    # pyrefly: ignore [no-matching-overload]
    mr_created: int = Field(default=0, example=8)
    # pyrefly: ignore [no-matching-overload]
    mr_merged: int = Field(default=0, example=6)
    # pyrefly: ignore [no-matching-overload]
    mr_open: int = Field(default=0, example=2)
    # pyrefly: ignore [no-matching-overload]
    mr_closed: int = Field(default=0, example=0)
    # pyrefly: ignore [no-matching-overload]
    mr_assigned: int = Field(default=0, example=3)
    # pyrefly: ignore [no-matching-overload]
    issues_raised: int = Field(default=0, example=12)
    # pyrefly: ignore [no-matching-overload]
    issues_closed: int = Field(default=0, example=10)
    # pyrefly: ignore [no-matching-overload]
    issues_assigned: int = Field(default=0, example=5)
    ehrs_volunteer_sessions: int = Field(default=0, description="Team total attended EHRS volunteer sessions.")
    ehrs_volunteer_badges: int = Field(default=0, description="Team total EHRS volunteer badges.")
    org_activity_count: int = Field(default=0, description="Team total org activity source count.")
    # pyrefly: ignore [no-matching-overload]
    team_score: int = Field(default=0, description="Sum of all member scores.", example=152)


class TeamResult(BaseModel):
    # pyrefly: ignore [no-matching-overload]
    team_name: str = Field(..., example="Team Alpha")
    # pyrefly: ignore [no-matching-overload]
    project_name: str = Field(..., example="tools/my-project")
    members: List[MemberRow]
    totals: TeamTotals


class LeaderboardAnalyzeResponse(BaseModel):
    teams: List[TeamResult]


class TeamsListResponse(BaseModel):
    teams: List[Dict[str, Any]]
