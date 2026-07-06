from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session

# pyrefly: ignore [missing-import]
from app.dependencies import get_current_user, get_db

# pyrefly: ignore [missing-import]
from app.schemas.education import EducationListResponse, EducationPayload, EducationRecord, EducationUpdatePayload

# pyrefly: ignore [missing-import]
from app.schemas.roster import (
    CreateMyTeamPayload,
    MembershipRecord,
    SelfProfileUpdatePayload,
    SetBatchPayload,
    TeamRecord,
    UserRecord,
)
from internship_activity_tracker.application import education_service, team_service, user_service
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


@router.get(
    "/team/history",
    summary="My Team History",
    description="Returns every team this user has ever been a member of, newest first.",
    # pyrefly: ignore [bad-argument-type]
    responses=_401,
)
def get_my_team_history(db: Session = Depends(get_db), current_user: User = Depends(get_current_user)):
    rows = team_service.get_my_membership_history(db, current_user)
    return {"history": [MembershipRecord(**r) for r in rows]}


@router.post(
    "/team",
    response_model=TeamRecord,
    summary="Create My Team",
    description=(
        "Intern creates a new team inside their own batch and is automatically added as the first member. "
        "Team names must be unique across all batches."
    ),
    response_description="The newly created team.",
    responses={
        **_401,
        403: {"description": "Only interns can use this endpoint."},
        409: {"description": "A team with that name already exists."},
    },
)
def create_my_team(
    payload: CreateMyTeamPayload, db: Session = Depends(get_db), current_user: User = Depends(get_current_user)
):
    if current_user.batch_id is None:
        raise HTTPException(status_code=403, detail="You must be assigned to a batch before creating a team.")
    result = team_service.create_my_team(db, current_user, name=payload.name, batch_id=current_user.batch_id)
    return TeamRecord(**result)


@router.post(
    "/team/join/{team_id}",
    response_model=UserRecord,
    summary="Join a Team",
    description=(
        "Intern joins an existing team. If the intern is already in another team, they are automatically moved."
    ),
    response_description="Updated user profile showing the new team.",
    responses={
        **_401,
        403: {"description": "Team changes are disabled for your batch."},
        404: {"description": "Team not found."},
    },
)
def join_team(team_id: int, db: Session = Depends(get_db), current_user: User = Depends(get_current_user)):
    result = team_service.join_team(db, current_user, team_id)
    return UserRecord(**result)


@router.delete(
    "/team",
    response_model=UserRecord,
    summary="Leave My Team",
    description="Intern leaves their current team. Membership history is preserved.",
    response_description="Updated user profile with team cleared.",
    responses={
        **_401,
        409: {"description": "You are not in a team."},
    },
)
def leave_my_team(db: Session = Depends(get_db), current_user: User = Depends(get_current_user)):
    if not current_user.team_id:
        raise HTTPException(status_code=409, detail="You are not in a team.")
    result = team_service.leave_team(db, current_user, current_user.team_id)
    return UserRecord(**result)


@router.get(
    "/education",
    response_model=EducationListResponse,
    summary="My Education",
    description="Returns all education entries for the currently logged-in user, ordered by start date descending.",
    response_description="List of education entries.",
    # pyrefly: ignore [bad-argument-type]
    responses=_401,
)
def get_my_education(db: Session = Depends(get_db), current_user: User = Depends(get_current_user)):
    entries = education_service.list_education(db, current_user, current_user.id)
    return EducationListResponse(education=[EducationRecord(**e) for e in entries])


@router.post(
    "/education",
    response_model=EducationRecord,
    status_code=201,
    summary="Create My Education Entry",
    description="Add a new education entry to your own profile.",
    response_description="The newly created education entry.",
    responses=_401,
)
def create_my_education(
    payload: EducationPayload, db: Session = Depends(get_db), current_user: User = Depends(get_current_user)
):
    result = education_service.create_education(db, current_user, current_user.id, payload.model_dump())
    return EducationRecord(**result)


@router.patch(
    "/education/{entry_id}",
    response_model=EducationRecord,
    summary="Update My Education Entry",
    description="Update one or more fields of one of your own education entries.",
    response_description="The updated education entry.",
    responses={**_401, 404: {"description": "Education entry not found."}},
)
def update_my_education(
    entry_id: int,
    payload: EducationUpdatePayload,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    result = education_service.update_education(
        db, current_user, entry_id, payload.model_dump(exclude_unset=True)
    )
    return EducationRecord(**result)


@router.delete(
    "/education/{entry_id}",
    summary="Delete My Education Entry",
    description="Permanently delete one of your own education entries.",
    response_description="Status ok.",
    responses={**_401, 404: {"description": "Education entry not found."}},
)
def delete_my_education(
    entry_id: int,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    education_service.delete_education(db, current_user, entry_id)
    return {"status": "ok"}
