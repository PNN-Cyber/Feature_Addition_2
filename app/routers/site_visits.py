from typing import List

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.orm import Session

# pyrefly: ignore [missing-import]
from app.dependencies import get_current_user, get_db

# pyrefly: ignore [missing-import]
from app.schemas.site_visits import SiteVisitCreate, SiteVisitResponse
from internship_activity_tracker.application import site_visit_service

router = APIRouter(prefix="/site-visits", tags=["Site Visits"])


@router.post("/", response_model=SiteVisitResponse)
def log_site_visit(
    visit_data: SiteVisitCreate,
    db: Session = Depends(get_db),
    current_user=Depends(get_current_user),
):
    """Faculty endpoint to log a surprise site visit for an assigned intern."""
    user_role = getattr(current_user, "role", None) or current_user.get("role")
    user_id = getattr(current_user, "id", None) or current_user.get("id")

    if user_role != "faculty":
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Only faculty can log site visits",
        )

    return site_visit_service.create_site_visit(db=db, faculty_id=user_id, visit_data=visit_data)


@router.get("/flagged", response_model=List[SiteVisitResponse])
def get_flagged_site_visits(
    db: Session = Depends(get_db),
    current_user=Depends(get_current_user),
):
    """Incharge endpoint to view all flagged compliance violations."""
    user_role = getattr(current_user, "role", None) or current_user.get("role")

    if user_role != "incharge":
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Only incharges can view flagged visits",
        )

    return site_visit_service.get_flagged_visits(db=db)
