"""
FastAPI router for the Post-Internship Feedback Form (Format 7).

Endpoints
─────────
  POST /internship-feedback           — intern submits once
  GET  /internship-feedback/me        — intern reads own submission
  GET  /internship-feedback/status/{user_id} — dashboard status (any role)
  GET  /internship-feedback/{user_id} — read any user's feedback (role-scoped)

Security
────────
  • Only interns can POST.
  • Interns can only GET their own record.
  • Mentors read any intern in their assigned batches.
  • Admins read any record.
  • No PUT / PATCH / DELETE — feedback is immutable after submission.
"""

from __future__ import annotations

from fastapi import APIRouter, Depends, status
from sqlalchemy.orm import Session

# pyrefly: ignore [missing-import]
from app.dependencies import get_current_user, get_db

# pyrefly: ignore [missing-import]
from app.schemas.feedback import FeedbackResponse, FeedbackStatusResponse, FeedbackSubmitPayload
from internship_activity_tracker.application import feedback_service
from internship_activity_tracker.infrastructure.models import User

router = APIRouter(tags=["Internship Feedback"])

_401 = {401: {"description": "Corpus login required."}}
_403 = {403: {"description": "Permission denied."}}
_404 = {404: {"description": "Feedback not found."}}
_409 = {409: {"description": "Feedback already submitted."}}
_422 = {422: {"description": "Validation error — missing/invalid fields or prerequisite approvals not met."}}


@router.post(
    "",
    response_model=FeedbackResponse,
    status_code=status.HTTP_201_CREATED,
    summary="Submit Post-Internship Feedback (Format 7)",
    description=(
        "Interns submit their post-internship feedback form (Format 7) exactly once. "
        "Both faculty approval and mentor approval must be granted before submission is allowed. "
        "The form includes Likert-scale ratings for all 14 Format 7 statements, "
        "categorical fields (career_relevance, overall_rating), and free-text reflections. "
        "Once submitted, the form is immutable — no edits or deletions are possible."
    ),
    response_description="The submitted feedback record.",
    responses={**_401, **_403, **_409, **_422},
)
def submit_feedback(
    payload: FeedbackSubmitPayload,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> FeedbackResponse:
    result = feedback_service.submit_feedback(db, current_user, payload.model_dump())
    return FeedbackResponse(**result)


@router.get(
    "/me",
    response_model=FeedbackResponse,
    summary="Get My Feedback",
    description=(
        "Returns the currently logged-in intern's own feedback record. "
        "Returns 404 if the intern has not yet submitted their feedback."
    ),
    response_description="The intern's own feedback record.",
    responses={**_401, **_403, **_404},
)
def get_my_feedback(
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> FeedbackResponse:
    from internship_activity_tracker.application.exceptions import NotFoundError

    result = feedback_service.get_my_feedback(db, current_user)
    if result is None:
        raise NotFoundError("You have not submitted your internship feedback yet.")
    return FeedbackResponse(**result)


@router.get(
    "/status/{user_id}",
    response_model=FeedbackStatusResponse,
    summary="Get Feedback Submission Status",
    description=(
        "Returns a lightweight status indicating whether the specified intern has submitted "
        "their post-internship feedback form. Used for dashboard cards. "
        "Accessible to all authenticated users (interns see only their own status, "
        "mentors see interns in their batches, admins see all)."
    ),
    response_description="Feedback submission status for the specified user.",
    responses={**_401, **_404},
)
def get_feedback_status(
    user_id: int,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> FeedbackStatusResponse:
    # Permission: intern may only check their own status
    from sqlalchemy import select

    from internship_activity_tracker.application.exceptions import ForbiddenError, NotFoundError
    from internship_activity_tracker.infrastructure.models import User as DbUser

    target = db.scalar(select(DbUser).where(DbUser.id == user_id))
    if target is None:
        raise NotFoundError("User not found.")
    if current_user.role == "intern" and current_user.id != user_id:
        raise ForbiddenError("You can only view your own feedback status.")
    if current_user.role == "mentor":
        allowed = {a.batch_id for a in current_user.mentor_batches}
        if target.batch_id not in allowed:
            raise ForbiddenError("You do not have access to this intern's feedback status.")

    result = feedback_service.get_feedback_status(db, user_id)
    return FeedbackStatusResponse(**result)


@router.get(
    "/{user_id}",
    response_model=FeedbackResponse,
    summary="Get Feedback by User ID",
    description=(
        "Returns the full feedback record for a specific intern. "
        "Interns may only retrieve their own record. "
        "Mentors may retrieve records for interns in their assigned batches. "
        "Admins may retrieve any record."
    ),
    response_description="The feedback record for the specified user.",
    responses={**_401, **_403, **_404},
)
def get_feedback_by_user(
    user_id: int,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> FeedbackResponse:
    result = feedback_service.get_feedback_by_user(db, current_user, user_id)
    return FeedbackResponse(**result)
