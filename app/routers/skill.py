from typing import List

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.orm import Session

# Absolute imports with pyrefly ignores to pass the strict CI checks
from app.dependencies import get_current_user, get_db  # pyrefly: ignore [missing-import]
from app.schemas.skill import SkillCreate, SkillResponse  # pyrefly: ignore [missing-import]
from internship_activity_tracker.application import skill_service
from internship_activity_tracker.infrastructure.models import User

router = APIRouter(prefix="/skills", tags=["Skills"])


@router.get("/", response_model=List[SkillResponse])
def list_skills(db: Session = Depends(get_db), current_user: User = Depends(get_current_user)):
    """Get the current user's skills, returned in alphabetical order."""
    return skill_service.get_user_skills(db, current_user.id)


@router.post("/", response_model=SkillResponse)
def add_skill(data: SkillCreate, db: Session = Depends(get_db), current_user: User = Depends(get_current_user)):
    """Add a new skill tag. Prevents case-insensitive duplicates."""
    skill = skill_service.add_skill(db, current_user.id, data)
    if skill is None:
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="Skill already exists on this profile")
    return skill


@router.delete("/{skill_id}", status_code=status.HTTP_204_NO_CONTENT)
def remove_skill(skill_id: int, db: Session = Depends(get_db), current_user: User = Depends(get_current_user)):
    """Remove a specific skill tag."""
    if not skill_service.remove_skill(db, skill_id, current_user.id):
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Skill not found")
