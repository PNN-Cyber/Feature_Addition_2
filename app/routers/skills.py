from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy import func
from sqlalchemy.orm import Session

# pyrefly: ignore [missing-import]
from app.dependencies import get_current_user, get_db

# pyrefly: ignore [missing-import]
from app.schemas.skills import SkillCreatePayload, SkillRecord

from internship_activity_tracker.infrastructure.models import Skill, User

router = APIRouter(prefix="/skills", tags=["Skills"])


@router.get("/", response_model=list[SkillRecord])
def list_my_skills(
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    return db.query(Skill).filter(Skill.user_id == current_user.id).order_by(Skill.name).all()


@router.post("/", response_model=SkillRecord, status_code=status.HTTP_201_CREATED)
def add_my_skill(
    payload: SkillCreatePayload,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    normalized_name = payload.name.strip().lower()
    if not normalized_name:
        raise HTTPException(status_code=422, detail="Skill name is required.")

    existing = (
        db.query(Skill)
        .filter(Skill.user_id == current_user.id)
        .filter(func.lower(Skill.name) == normalized_name)
        .first()
    )
    if existing:
        raise HTTPException(status_code=409, detail="Skill already exists for this user.")

    skill = Skill(
        user_id=current_user.id,
        name=normalized_name,
        proficiency=payload.proficiency.strip().lower() if payload.proficiency else None,
    )
    db.add(skill)
    db.commit()
    db.refresh(skill)
    return skill


@router.delete("/{skill_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_my_skill(
    skill_id: int,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    skill = db.query(Skill).filter(Skill.id == skill_id, Skill.user_id == current_user.id).first()
    if not skill:
        raise HTTPException(status_code=404, detail="Skill not found.")

    db.delete(skill)
    db.commit()
    return None
