from fastapi import APIRouter, Depends, Query

from app.dependencies import get_optional_gitlab_client
from internship_activity_tracker.application import hackathon_service

router = APIRouter(prefix="/hackathons", tags=["Hackathons"])


@router.get(
    "/{hackathon_id}/projects/{project_id}/contributions",
    summary="Calculate hackathon contribution percentages",
    description="Returns contribution counts and percentage shares for team members within the requested hackathon date range.",
)
def get_hackathon_project_contributions(
    hackathon_id: int,
    project_id: int,
    team_members: str | None = Query(default=None, description="Comma-separated GitLab usernames"),
    project_path: str | None = Query(default=None),
    start_date: str | None = Query(default=None),
    end_date: str | None = Query(default=None),
    client=Depends(get_optional_gitlab_client),
):
    return hackathon_service.calculate_team_member_contributions(
        client,
        hackathon_id=hackathon_id,
        project_id=project_id,
        project_path=project_path,
        start_date=start_date,
        end_date=end_date,
        team_members=team_members,
    )
