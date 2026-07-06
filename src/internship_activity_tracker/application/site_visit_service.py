from typing import List

from fastapi import HTTPException, status
from sqlalchemy.orm import Session

# pyrefly: ignore [missing-import]
from app.schemas.site_visits import SiteVisitCreate
from internship_activity_tracker.infrastructure.models import FacultySiteVisit, User


def create_site_visit(db: Session, faculty_id: int, visit_data: SiteVisitCreate) -> FacultySiteVisit:
    intern = db.query(User).filter(User.id == visit_data.user_id).first()
    if not intern:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Intern not found")

    # Scoping rule: Faculty can only log visits for their assigned interns
    if getattr(intern, "faculty_id", None) != faculty_id:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Not authorized to log visits for this intern",
        )

    # Compliance Flagging Logic
    flagged = False
    if not visit_data.intern_present and not visit_data.prior_intimation_given:
        # TODO: Issue #21 - Cross-reference with Approved Leave records here.
        # If no approved leave is found for visit_data.visit_date, flag the record.
        flagged = True

    new_visit = FacultySiteVisit(
        user_id=visit_data.user_id,
        visited_by=faculty_id,
        visit_date=visit_data.visit_date,
        intern_present=visit_data.intern_present,
        prior_intimation_given=visit_data.prior_intimation_given,
        remarks=visit_data.remarks,
        flagged=flagged,
    )

    db.add(new_visit)
    db.commit()
    db.refresh(new_visit)
    return new_visit


def get_flagged_visits(db: Session) -> List[FacultySiteVisit]:
    """Incharge-facing view to surface all flagged compliance violations."""
    return db.query(FacultySiteVisit).filter(FacultySiteVisit.flagged.is_(True)).all()
