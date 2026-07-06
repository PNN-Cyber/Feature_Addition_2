from datetime import date

from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

from app.dependencies import get_current_user, get_db
from app.schemas.worklog_faculty_approval import (
    FacultyApprovalActionPayload,
    FacultyApprovalListResponse,
    FacultyApprovalRecord,
    FacultyPendingWeeksResponse,
)
from internship_activity_tracker.application import worklog_faculty_approval_service
from internship_activity_tracker.infrastructure.models import User

router = APIRouter(tags=["Worklog Faculty Approvals"])


@router.get(
    "/pending",
    response_model=FacultyPendingWeeksResponse,
    summary="List Pending Faculty Worklog Weeks",
    description="Lists assigned interns' ISO weeks that are ready for faculty approval or rejection.",
)
def list_pending_weeks(db: Session = Depends(get_db), current_user: User = Depends(get_current_user)):
    weeks = worklog_faculty_approval_service.list_pending_weeks(db, current_user)
    return FacultyPendingWeeksResponse(weeks=weeks)


@router.post(
    "/{user_id}/{week_start_date}",
    response_model=FacultyApprovalRecord,
    summary="Approve Or Reject Faculty Worklog Week",
    description="Records a faculty approval decision for one intern's ISO week.",
)
def decide_week(
    user_id: int,
    week_start_date: date,
    payload: FacultyApprovalActionPayload,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    result = worklog_faculty_approval_service.record_faculty_decision(
        db,
        current_user,
        user_id,
        week_start_date,
        payload.status,
        payload.comments,
    )
    return FacultyApprovalRecord(**result)


@router.get(
    "/my",
    response_model=FacultyApprovalListResponse,
    summary="List My Faculty Worklog Reviews",
    description="Returns the current intern's weekly faculty approval/rejection history, including rejection comments.",
)
def list_my_reviews(db: Session = Depends(get_db), current_user: User = Depends(get_current_user)):
    approvals = worklog_faculty_approval_service.list_my_faculty_reviews(db, current_user)
    return FacultyApprovalListResponse(approvals=approvals)
