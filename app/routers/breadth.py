from __future__ import annotations

from typing import Optional

from fastapi import APIRouter, Depends, Query
from sqlalchemy.orm import Session

# pyrefly: ignore [missing-import]
from app.dependencies import get_current_user, get_db

# pyrefly: ignore [missing-import]
from app.schemas.breadth import OrgActivityBreadthResponse
from internship_activity_tracker.application import breadth_service
from internship_activity_tracker.infrastructure.models import User

router = APIRouter(tags=["Breadth"])


@router.get(
    "/org-activities",
    response_model=OrgActivityBreadthResponse,
    summary="Get Org-Activity Breadth",
    description=(
        "distinct_org_activities_participated — hackathon submissions + distinct Activity Point "
        "Programme activity_key entries. Currently always 0 — hackathons (#29-#32) and the "
        "Activity Point Programme (#61) aren't implemented in this codebase yet; this endpoint "
        "and aggregation are ready to return real numbers once they land."
    ),
    # pyrefly: ignore [bad-argument-type]
    responses={401: {"description": "Corpus login required."}},
)
def get_org_activities(
    user_id: Optional[int] = Query(default=None, description="Mentor/admin only — defaults to the caller."),
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    return OrgActivityBreadthResponse(**breadth_service.get_org_activity_breadth(db, current_user, user_id))
