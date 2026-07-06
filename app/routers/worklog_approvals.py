"""
Router for faculty/mentor worklog approval operations.
"""

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.orm import Session

# pyrefly: ignore [missing-import]
from app.dependencies import (
    get_current_user,
    get_db,
    require_mentor_or_admin,
)

# pyrefly: ignore [missing-import]
from app.schemas.weekly_performance import (
    ApproveWorklogRequest,
    RejectWorklogRequest,
    WeeklyWorklogApprovalResponse,
)
from internship_activity_tracker.application import worklog_approval_service
from internship_activity_tracker.infrastructure.models import User

router = APIRouter(tags=["Worklog Approval"])

_401 = {401: {"description": "Authentication required."}}
_403 = {403: {"description": "Mentor or admin access required."}}


@router.post(
    "/approve/{intern_id}",
    response_model=WeeklyWorklogApprovalResponse,
    summary="Approve Intern Worklog",
    description="Faculty/mentor approves an intern's weekly worklog.",
    responses={**_401, **_403},
)
def approve_intern_worklog(
    intern_id: int,
    body: ApproveWorklogRequest,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_mentor_or_admin),
) -> WeeklyWorklogApprovalResponse:
    """Approve an intern's weekly worklog."""
    # Verify the intern exists
    intern = db.query(User).filter(User.id == intern_id).first()
    if not intern:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Intern with ID {intern_id} not found.",
        )

    # Verify the approver (mentor/admin) has access to this intern's batch
    if current_user.role == "mentor" and intern.batch_id != current_user.batch_id:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="You do not have access to approve this intern's worklog.",
        )

    return worklog_approval_service.approve_worklog(
        db,
        intern_id,
        current_user,
        body.week_start_date,
    )


@router.post(
    "/reject/{intern_id}",
    response_model=WeeklyWorklogApprovalResponse,
    summary="Reject Intern Worklog",
    description="Faculty/mentor rejects an intern's weekly worklog with a reason.",
    responses={**_401, **_403},
)
def reject_intern_worklog(
    intern_id: int,
    body: RejectWorklogRequest,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_mentor_or_admin),
) -> WeeklyWorklogApprovalResponse:
    """Reject an intern's weekly worklog."""
    # Verify the intern exists
    intern = db.query(User).filter(User.id == intern_id).first()
    if not intern:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Intern with ID {intern_id} not found.",
        )

    # Verify the approver (mentor/admin) has access to this intern's batch
    if current_user.role == "mentor" and intern.batch_id != current_user.batch_id:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="You do not have access to reject this intern's worklog.",
        )

    return worklog_approval_service.reject_worklog(
        db,
        intern_id,
        current_user,
        body.week_start_date,
        body.rejection_reason,
    )


@router.get(
    "/status/{intern_id}/{week_start_date}",
    response_model=WeeklyWorklogApprovalResponse,
    summary="Get Worklog Approval Status",
    description="Get the approval status of an intern's worklog for a specific week.",
    responses={401: {"description": "Authentication required."}},
)
def get_worklog_status(
    intern_id: int,
    week_start_date: str,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> WeeklyWorklogApprovalResponse:
    """Get the approval status of an intern's worklog."""
    # Verify the intern exists
    intern = db.query(User).filter(User.id == intern_id).first()
    if not intern:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Intern with ID {intern_id} not found.",
        )

    # Users can check their own status, mentors can check their batch interns
    if current_user.id != intern_id and current_user.role == "mentor" and intern.batch_id != current_user.batch_id:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="You do not have access to view this worklog's approval status.",
        )

    return worklog_approval_service.get_worklog_approval_status(
        db,
        intern_id,
        week_start_date,
    )


@router.get(
    "/pending-batch",
    response_model=list[WeeklyWorklogApprovalResponse],
    summary="Get Pending Approvals for Batch",
    description="Get all pending worklog approvals for the mentor's batch.",
    responses={**_401, **_403},
)
def get_pending_batch_approvals(
    db: Session = Depends(get_db),
    current_user: User = Depends(require_mentor_or_admin),
) -> list[WeeklyWorklogApprovalResponse]:
    """Get all pending worklog approvals for the current mentor's batch."""
    if current_user.role not in ["mentor", "admin"]:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Only mentors and admins can view pending approvals.",
        )

    if not current_user.batch_id:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="User is not assigned to a batch.",
        )

    return worklog_approval_service.get_pending_approvals_for_batch(
        db,
        current_user.batch_id,
        current_user,
    )
