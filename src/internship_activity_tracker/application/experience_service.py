from typing import List, Optional

from sqlalchemy.orm import Session

from app.schemas.experience import ExperienceCreate, ExperienceUpdate
from src.internship_activity_tracker.infrastructure.models import Experience

# ... (rest of your service code)


def get_user_experiences(db: Session, user_id: int) -> List[Experience]:
    return db.query(Experience).filter(Experience.user_id == user_id).order_by(Experience.start_date.desc()).all()


def create_experience(db: Session, user_id: int, data: ExperienceCreate) -> Experience:
    new_exp = Experience(user_id=user_id, **data.model_dump())
    db.add(new_exp)
    db.commit()
    db.refresh(new_exp)
    return new_exp


def update_experience(db: Session, exp_id: int, user_id: int, data: ExperienceUpdate) -> Optional[Experience]:
    exp = db.query(Experience).filter(Experience.id == exp_id, Experience.user_id == user_id).first()
    if not exp:
        return None
    for field, value in data.model_dump(exclude_unset=True).items():
        setattr(exp, field, value)
    db.commit()
    db.refresh(exp)
    return exp


def delete_experience(db: Session, exp_id: int, user_id: int) -> bool:
    exp = db.query(Experience).filter(Experience.id == exp_id, Experience.user_id == user_id).first()
    if not exp:
        return False
    db.delete(exp)
    db.commit()
    return True
