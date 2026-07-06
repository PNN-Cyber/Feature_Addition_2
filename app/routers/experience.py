from typing import List

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.orm import Session

from app.dependencies import get_current_user, get_db
from app.schemas.experience import ExperienceCreate, ExperienceResponse, ExperienceUpdate
from src.internship_activity_tracker.application import experience_service
from src.internship_activity_tracker.infrastructure.models import User

router = APIRouter(prefix="/experiences", tags=["Experience"])


@router.get("/", response_model=List[ExperienceResponse])
def list_experiences(db: Session = Depends(get_db), current_user: User = Depends(get_current_user)):
    user_id: int = current_user.id
    return experience_service.get_user_experiences(db, user_id)


@router.post("/", response_model=ExperienceResponse)
def add_experience(
    data: ExperienceCreate, db: Session = Depends(get_db), current_user: User = Depends(get_current_user)
):
    user_id: int = current_user.id
    return experience_service.create_experience(db, user_id, data)


@router.put("/{exp_id}", response_model=ExperienceResponse)
def edit_experience(
    exp_id: int, data: ExperienceUpdate, db: Session = Depends(get_db), current_user: User = Depends(get_current_user)
):
    user_id: int = current_user.id
    exp = experience_service.update_experience(db, exp_id, user_id, data)
    if exp is None:
        raise HTTPException(status_code=404, detail="Experience not found")
    return exp


@router.delete("/{exp_id}", status_code=status.HTTP_204_NO_CONTENT)
def remove_experience(exp_id: int, db: Session = Depends(get_db), current_user: User = Depends(get_current_user)):
    user_id: int = current_user.id
    if not experience_service.delete_experience(db, exp_id, user_id):
        raise HTTPException(status_code=404, detail="Experience not found")
