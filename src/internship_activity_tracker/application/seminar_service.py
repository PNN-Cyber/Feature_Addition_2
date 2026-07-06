from typing import Optional

from fastapi import HTTPException, status
from sqlalchemy.orm import Session

# pyrefly: ignore [missing-import]
from app.schemas.seminar_evaluation import SeminarEvaluationCreate
from internship_activity_tracker.infrastructure.models import (
    SeminarEvaluation,
    SeminarEvaluationCommitteeMember,
)


def create_seminar_evaluation(
    db: Session, faculty_id: int, evaluation_data: SeminarEvaluationCreate
) -> SeminarEvaluation:
    # 1. Enforce Uniqueness: Check if an evaluation already exists
    existing = db.query(SeminarEvaluation).filter(SeminarEvaluation.user_id == evaluation_data.user_id).first()
    if existing:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Evaluation already exists for this intern",
        )

    # 2. Create the evaluation record
    new_eval = SeminarEvaluation(
        user_id=evaluation_data.user_id,
        conducted_at=evaluation_data.conducted_at,
        quality_of_content=evaluation_data.quality_of_content,
        planning_and_organization=evaluation_data.planning_and_organization,
        effectiveness_of_presentation=evaluation_data.effectiveness_of_presentation,
        depth_of_knowledge=evaluation_data.depth_of_knowledge,
        overall_result=evaluation_data.overall_result,
        remarks=evaluation_data.remarks,
        recorded_by=faculty_id,
    )

    db.add(new_eval)
    db.flush()  # Flush to get the ID for the committee members

    # 3. Add committee members
    for member_id in evaluation_data.committee_member_ids:
        member = SeminarEvaluationCommitteeMember(seminar_evaluation_id=new_eval.id, faculty_id=member_id)
        db.add(member)

    db.commit()
    db.refresh(new_eval)
    return new_eval


def get_seminar_evaluation(db: Session, user_id: int) -> Optional[SeminarEvaluation]:
    return db.query(SeminarEvaluation).filter(SeminarEvaluation.user_id == user_id).first()
