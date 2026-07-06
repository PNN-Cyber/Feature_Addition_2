"""Weekly worklog approval routes — faculty tier and mentor tier (independent of each other)."""

from datetime import date

from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

# pyrefly: ignore [missing-import]
from app.dependencies import get_current_user, get_db

# pyrefly: ignore [missing-import]
from app.schemas.worklog import WorklogApprovalActionPayload, WorklogApprovalListResponse, WorklogApprovalRecord
from internship_activity_tracker.application import worklog_faculty_approval_service, worklog_mentor_approval_service
from internship_activity_tracker.infrastructure.models import User

router = APIRouter(tags=["Worklog Approvals"])

_401 = {401: {"description": "Corpus login required."}}
_403 = {403: {"description": "Not authorized for this review tier."}}
_404 = {404: {"description": "User not found."}}
_409 = {409: {"description": "Invalid action, non-Monday week_start_date, or week not yet self-approved."}}


@router.get(
    "/faculty",
    response_model=WorklogApprovalListResponse,
    summary="List Faculty-Tier Approvals",
    description="Faculty-only: lists worklog approval rows for interns assigned to the logged-in faculty member.",
    response_description="List of approval records.",
    # pyrefly: ignore [bad-argument-type]
    responses={**_401, **_403},
)
def list_faculty_approvals(db: Session = Depends(get_db), current_user: User = Depends(get_current_user)):
    rows = worklog_faculty_approval_service.list_pending_weeks(db, current_user)
    return WorklogApprovalListResponse(approvals=[WorklogApprovalRecord(**row) for row in rows])


@router.post(
    "/faculty/{user_id}/{week_start_date}",
    response_model=WorklogApprovalRecord,
    summary="Approve/Reject a Week (Faculty Tier)",
    description=(
        "Faculty-only: approve or reject an intern's week. `week_start_date` must be the Monday of an ISO week. "
        "Blocked unless every expected daily entry for that week is already self-approved. "
        "Restricted to interns where `intern.faculty_id == faculty.id`."
    ),
    response_description="The updated approval record.",
    # pyrefly: ignore [bad-argument-type]
    responses={**_401, **_403, **_404, **_409},
)
def review_faculty_week(
    user_id: int,
    week_start_date: date,
    payload: WorklogApprovalActionPayload,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    result = worklog_faculty_approval_service.review_week(
        db, current_user, user_id, week_start_date, payload.action, payload.comments
    )
    return WorklogApprovalRecord(**result)


@router.get(
    "/mentor",
    response_model=WorklogApprovalListResponse,
    summary="List Mentor-Tier Approvals",
    description=(
        "Mentor-only: lists worklog approval rows for interns in the logged-in mentor's accessible batches "
        "(via the existing mentor_batches assignment)."
    ),
    response_description="List of approval records.",
    # pyrefly: ignore [bad-argument-type]
    responses={**_401, **_403},
)
def list_mentor_approvals(db: Session = Depends(get_db), current_user: User = Depends(get_current_user)):
    rows = worklog_mentor_approval_service.list_pending_weeks(db, current_user)
    return WorklogApprovalListResponse(approvals=[WorklogApprovalRecord(**row) for row in rows])


@router.post(
    "/mentor/{user_id}/{week_start_date}",
    response_model=WorklogApprovalRecord,
    summary="Approve/Reject a Week (Mentor Tier)",
    description=(
        "Mentor-only: approve or reject an intern's week. `week_start_date` must be the Monday of an ISO week. "
        "Blocked unless every expected daily entry for that week is already self-approved. "
        "Restricted via the existing mentor_batches / can_access_batch check. "
        "Independent of the faculty tier — neither blocks the other."
    ),
    response_description="The updated approval record.",
    # pyrefly: ignore [bad-argument-type]
    responses={**_401, **_403, **_404, **_409},
)
def review_mentor_week(
    user_id: int,
    week_start_date: date,
    payload: WorklogApprovalActionPayload,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    result = worklog_mentor_approval_service.review_week(
        db, current_user, user_id, week_start_date, payload.action, payload.comments
    )
    return WorklogApprovalRecord(**result)
