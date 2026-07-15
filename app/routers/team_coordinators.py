from fastapi import APIRouter, Depends, Query, status
from sqlalchemy.orm import Session

# pyrefly: ignore [missing-import]
from app.dependencies import get_current_user, get_db

# pyrefly: ignore [missing-import]
from app.schemas.team_coordinator import TeamCoordinatorDesignatePayload, TeamCoordinatorRecord
from internship_activity_tracker.application import team_coordinator_service
from internship_activity_tracker.infrastructure.models import User

router = APIRouter(prefix="/teams", tags=["Team Coordinators"])


@router.get("/{team_id}/team-coordinators", response_model=list[TeamCoordinatorRecord])
def list_team_coordinators(
    team_id: int,
    active_only: bool = Query(default=True, description="If true, only list active designations."),
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    return team_coordinator_service.list_team_coordinators(db, current_user, team_id, active_only=active_only)


@router.post(
    "/{team_id}/team-coordinators",
    response_model=TeamCoordinatorRecord,
    status_code=status.HTTP_201_CREATED,
)
def designate_team_coordinator(
    team_id: int,
    payload: TeamCoordinatorDesignatePayload,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    return team_coordinator_service.designate_team_coordinator(db, current_user, team_id, payload.user_id)


@router.delete(
    "/{team_id}/team-coordinators/{user_id}",
    status_code=status.HTTP_204_NO_CONTENT,
)
def revoke_team_coordinator(
    team_id: int,
    user_id: int,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    team_coordinator_service.revoke_team_coordinator(db, current_user, team_id, user_id)
    return None
