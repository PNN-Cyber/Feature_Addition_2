from typing import List, Optional

from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.schemas.skill import SkillCreate  # pyrefly: ignore [missing-import]
from internship_activity_tracker.infrastructure.models import Skill


def get_user_skills(db: Session, user_id: int) -> List[Skill]:
    # Returning in alphabetical order makes sense for a chip/tag list
    return db.query(Skill).filter(Skill.user_id == user_id).order_by(Skill.name.asc()).all()


def add_skill(db: Session, user_id: int, data: SkillCreate) -> Optional[Skill]:
    # 1. Normalize name to lowercase to prevent duplicates (e.g., "Python" vs "python")
    normalized_name = data.name.strip().lower()

    # 2. Pre-flight uniqueness check
    existing_skill = db.query(Skill).filter(Skill.user_id == user_id, Skill.name == normalized_name).first()

    if existing_skill:
        return None  # We will raise an HTTPException in the router if this happens

    # 3. Create and commit
    new_skill = Skill(user_id=user_id, name=normalized_name, proficiency=data.proficiency)

    db.add(new_skill)
    try:
        db.commit()
        db.refresh(new_skill)
        return new_skill
    except IntegrityError:
        db.rollback()
        return None


def remove_skill(db: Session, skill_id: int, user_id: int) -> bool:
    skill = db.query(Skill).filter(Skill.id == skill_id, Skill.user_id == user_id).first()
    if not skill:
        return False

    db.delete(skill)
    db.commit()
    return True
