from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

# pyrefly: ignore [missing-import]
from app.dependencies import get_current_user, get_db

# pyrefly: ignore [missing-import]
from app.schemas.roster import BatchRecord, SelectorTreeResponse, TeamRecord, UserRecord
from internship_activity_tracker.application import selector_service
from internship_activity_tracker.infrastructure.models import User

router = APIRouter(tags=["Selector"])


@router.get(
    "",
    response_model=SelectorTreeResponse,
    summary="Get Selector Tree",
    description=(
        "Returns a scoped tree of batches, teams, and users visible to the current user. "
        "Used by the frontend to populate dropdown selectors. "
        "Admins get everything; mentors get their assigned batches and members; interns get only their own batch and team."
    ),
    response_description="Flat lists of batches, teams, and users scoped to the current user's role.",
    responses={401: {"description": "Corpus login required."}},
)
def get_selector_tree(db: Session = Depends(get_db), current_user: User = Depends(get_current_user)):
    payload = selector_service.get_scoped_tree(db, current_user)
    return SelectorTreeResponse(
        batches=[BatchRecord(**row) for row in payload["batches"]],
        teams=[TeamRecord(**row) for row in payload["teams"]],
        users=[UserRecord(**row) for row in payload["users"]],
    )
