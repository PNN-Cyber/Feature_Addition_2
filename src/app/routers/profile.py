from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

# pyrefly: ignore [missing-import]
from app.dependencies import get_current_user, get_db

# pyrefly: ignore [missing-import]
from app.schemas.roster import ExperienceListResponse, ExperiencePayload, ExperienceRecord, ExperienceUpdatePayload
from internship_activity_tracker.application import experience_service
from internship_activity_tracker.infrastructure.models import User

router = APIRouter(tags=["Profile"])

_401 = {401: {"description": "Corpus login required."}}
_404 = {404: {"description": "Experience not found."}}


@router.post(
    "/experience",
    response_model=ExperienceRecord,
    summary="Add Experience",
    description="Add an experience entry to the currently logged-in user's profile.",
    response_description="The newly created experience entry.",
    responses={**_401},
)
def create_experience(
    payload: ExperiencePayload, db: Session = Depends(get_db), current_user: User = Depends(get_current_user)
):
    return ExperienceRecord(**experience_service.create_experience(db, current_user, payload.model_dump()))


@router.get(
    "/experience",
    response_model=ExperienceListResponse,
    summary="List My Experience",
    description="Returns the current user's experience entries ordered by start date, newest first.",
    response_description="Experience entries for the logged-in user.",
    responses={**_401},
)
def list_experiences(db: Session = Depends(get_db), current_user: User = Depends(get_current_user)):
    return ExperienceListResponse(experiences=experience_service.list_my_experiences(db, current_user))


@router.put(
    "/experience/{experience_id}",
    response_model=ExperienceRecord,
    summary="Update Experience",
    description="Update one of the current user's experience entries.",
    response_description="The updated experience entry.",
    responses={**_401, **_404, 403: {"description": "Cannot edit another user's experience."}},
)
def update_experience(
    experience_id: int,
    payload: ExperienceUpdatePayload,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    return ExperienceRecord(
        **experience_service.update_experience(db, current_user, experience_id, payload.model_dump(exclude_unset=True))
    )


@router.delete(
    "/experience/{experience_id}",
    summary="Delete Experience",
    description="Delete one of the current user's experience entries.",
    response_description="Status ok.",
    responses={**_401, **_404, 403: {"description": "Cannot delete another user's experience."}},
)
def delete_experience(
    experience_id: int, db: Session = Depends(get_db), current_user: User = Depends(get_current_user)
):
    experience_service.delete_experience(db, current_user, experience_id)
    return {"status": "ok"}
