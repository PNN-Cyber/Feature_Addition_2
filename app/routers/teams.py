from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy.orm import Session

# pyrefly: ignore [missing-import]
from app.dependencies import get_current_user, get_db

# pyrefly: ignore [missing-import]
from app.schemas.roster import (
    AddTeamMemberPayload,
    TeamDetailRecord,
    TeamListResponse,
    TeamPayload,
    TeamRecord,
    TeamUpdatePayload,
    UserRecord,
)
from internship_activity_tracker.application import team_service, user_service
from internship_activity_tracker.infrastructure.models import User

router = APIRouter(tags=["Teams"])

_401 = {401: {"description": "Corpus login required."}}
_404_team = {404: {"description": "Team not found."}}


@router.get(
    "/",
    response_model=TeamListResponse,
    summary="List Teams",
    description=(
        "Returns all teams visible to the current user. "
        "Filter by one or more batch IDs using `batch_ids`. "
        "Use `active_only=true` to exclude teams with no current members."
    ),
    response_description="List of teams.",
    # pyrefly: ignore [bad-argument-type]
    responses=_401,
)
def list_teams(
    batch_ids: str | None = Query(
        default=None,
        description="Comma-separated batch IDs to filter by.",
        # pyrefly: ignore [bad-argument-type]
        examples={"default": {"summary": "Example", "value": "1,2"}},
    ),
    active_only: bool = Query(default=False, description="If true, only return teams that currently have members."),
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    parsed_batch_ids = [int(item) for item in batch_ids.split(",") if item.strip()] if batch_ids else None
    return TeamListResponse(
        teams=team_service.list_teams(db, current_user, batch_ids=parsed_batch_ids, active_only=active_only)
    )


@router.post(
    "/",
    response_model=TeamRecord,
    summary="Create Team",
    description="Create a new team inside a batch. Team names must be unique across all batches.",
    response_description="The newly created team.",
    responses={
        **_401,
        409: {"description": "A team with that name already exists."},
    },
)
def create_team(payload: TeamPayload, db: Session = Depends(get_db), current_user: User = Depends(get_current_user)):
    return TeamRecord(**team_service.create_team(db, current_user, name=payload.name, batch_id=payload.batch_id))


@router.get(
    "/{team_id}",
    response_model=TeamDetailRecord,
    summary="Get Team",
    description="Returns a team's full detail — its members and their full join/leave membership history.",
    response_description="Team details, current members, and membership history.",
    responses={**_401, **_404_team},
)
def get_team(team_id: int, db: Session = Depends(get_db), current_user: User = Depends(get_current_user)):
    return TeamDetailRecord(**team_service.get_team_detail(db, current_user, team_id))


@router.patch(
    "/{team_id}",
    response_model=TeamRecord,
    summary="Update Team",
    description="Rename a team. The new name must still be unique across all batches.",
    response_description="The updated team.",
    responses={**_401, **_404_team},
)
def update_team(
    team_id: int,
    payload: TeamUpdatePayload,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    return TeamRecord(**team_service.update_team(db, current_user, team_id, name=payload.name))


@router.delete(
    "/{team_id}",
    summary="Delete Team",
    description="Delete a team. Membership history is preserved but the team is removed.",
    response_description="Status ok.",
    responses={**_401, **_404_team},
)
def delete_team(team_id: int, db: Session = Depends(get_db), current_user: User = Depends(get_current_user)):
    team_service.delete_team(db, current_user, team_id)
    return {"status": "ok"}


@router.post(
    "/{team_id}/users",
    response_model=UserRecord,
    summary="Add Member to Team",
    description="Add a user to a team by their Corpus username. The user must already exist in the system.",
    response_description="The updated user profile showing their new team.",
    responses={
        **_401,
        **_404_team,
        404: {"description": "Team or user not found."},
    },
)
def add_user(
    team_id: int,
    payload: AddTeamMemberPayload,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    user = user_service.get_user_by_corpus_username(db, payload.corpus_username)
    if user is None:
        raise HTTPException(status_code=404, detail="User not found.")
    return UserRecord(**team_service.join_team(db, current_user, team_id, target_user=user))


@router.delete(
    "/{team_id}/users/{user_id}",
    summary="Remove Member from Team",
    description="Remove a user from a team by their numeric user ID. The membership history (join/leave dates) is preserved.",
    response_description="Status ok.",
    responses={**_401, 404: {"description": "Team or user not found."}},
)
def remove_user(
    team_id: int, user_id: int, db: Session = Depends(get_db), current_user: User = Depends(get_current_user)
):
    user = user_service._get_user(db, user_id)
    team_service.leave_team(db, current_user, team_id, target_user=user)
    return {"status": "ok"}
