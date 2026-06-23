from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

# pyrefly: ignore [missing-import]
from app.dependencies import get_current_user, get_db

# pyrefly: ignore [missing-import]
from app.schemas.roster import SelfProfileUpdatePayload, SetBatchPayload, TeamRecord, UserRecord
from internship_activity_tracker.application import team_service, user_service
from internship_activity_tracker.application.serializers import user_to_dict
from internship_activity_tracker.infrastructure.models import User

router = APIRouter(tags=["Me"])

_401 = {401: {"description": "Corpus login required."}}


@router.get(
    "",
    response_model=UserRecord,
    summary="Get My Profile",
    description="Returns the full profile of the currently logged-in user — name, role, batch, team, and linked usernames.",
    response_description="The logged-in user's profile.",
    # pyrefly: ignore [bad-argument-type]
    responses=_401,
)
def get_me(current_user: User = Depends(get_current_user)):
    return UserRecord(**user_to_dict(current_user))


@router.patch(
    "",
    response_model=UserRecord,
    summary="Update My Profile",
    description=(
        "Update your own profile fields. "
        "You can set your GitLab username, a global (GitHub) username, a global email used in commits, "
        "and your date of joining. All fields are optional — only send what you want to change."
    ),
    response_description="Updated user profile.",
    # pyrefly: ignore [bad-argument-type]
    responses=_401,
)
def update_me(
    payload: SelfProfileUpdatePayload, db: Session = Depends(get_db), current_user: User = Depends(get_current_user)
):
    result = user_service.update_self_profile(db, current_user, payload.model_dump(exclude_unset=True))
    return UserRecord(**result)


@router.patch(
    "/batch",
    response_model=UserRecord,
    summary="Set My Batch",
    description="Assign yourself to a batch by its ID. Interns use this to join their cohort after registration.",
    response_description="Updated user profile with the new batch.",
    responses={
        401: {"description": "Corpus login required."},
        404: {"description": "Batch not found."},
    },
)
def set_my_batch(
    payload: SetBatchPayload, db: Session = Depends(get_db), current_user: User = Depends(get_current_user)
):
    result = user_service.set_self_batch(db, current_user, payload.batch_id)
    return UserRecord(**result)


@router.get(
    "/team",
    summary="Get My Team",
    description=(
        "Returns the team the logged-in user belongs to, along with all current teammates. "
        "Returns `{team: null, users: []}` if the user is not in any team."
    ),
    response_description="Team details and list of teammates.",
    # pyrefly: ignore [bad-argument-type]
    responses=_401,
)
def get_my_team(db: Session = Depends(get_db), current_user: User = Depends(get_current_user)):
    if not current_user.team_id:
        return {"team": None, "users": []}
    team = team_service.get_team(db, current_user, current_user.team_id)
    users = team_service.list_team_members(db, current_user, current_user.team_id)
    return {"team": TeamRecord(**team), "users": [UserRecord(**app_user) for app_user in users]}
