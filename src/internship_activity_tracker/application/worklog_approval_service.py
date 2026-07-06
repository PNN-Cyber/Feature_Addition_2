"""
Service for handling weekly worklog approvals.
"""

from datetime import datetime, timezone
from typing import Optional

from sqlalchemy.orm import Session

from internship_activity_tracker.infrastructure.models import User, WeeklyWorklogApproval
from app.schemas.weekly_performance import WeeklyWorklogApprovalResponse


def get_monday_of_week(date_str: str) -> str:
    """
    Ensure the given date is a Monday (start of the week).
    If not, return the Monday of that week.
    """
    from datetime import date, timedelta
    
    d = date.fromisoformat(date_str)
    # Monday is weekday 0
    days_back = d.weekday()
    monday = d - timedelta(days=days_back)
    return monday.isoformat()


def get_or_create_approval_record(
    db: Session,
    intern_id: int,
    week_start_date: str,
) -> WeeklyWorklogApproval:
    """Get or create an approval record for an intern's worklog."""
    week_start = get_monday_of_week(week_start_date)
    
    record = db.query(WeeklyWorklogApproval).filter(
        WeeklyWorklogApproval.intern_id == intern_id,
        WeeklyWorklogApproval.week_start_date == week_start,
    ).first()
    
    if not record:
        now = datetime.now(timezone.utc).isoformat()
        record = WeeklyWorklogApproval(
            intern_id=intern_id,
            week_start_date=week_start,
            status="pending",
            created_at=now,
            updated_at=now,
        )
        db.add(record)
        db.commit()
        db.refresh(record)
    
    return record


def approve_worklog(
    db: Session,
    intern_id: int,
    approver: User,
    week_start_date: str,
) -> WeeklyWorklogApprovalResponse:
    """Approve an intern's worklog for a given week."""
    record = get_or_create_approval_record(db, intern_id, week_start_date)
    
    now = datetime.now(timezone.utc).isoformat()
    record.status = "approved"
    record.approver_id = approver.id
    record.approved_at = now
    record.rejection_reason = None
    record.updated_at = now
    
    db.commit()
    db.refresh(record)
    
    return _approval_to_response(db, record)


def reject_worklog(
    db: Session,
    intern_id: int,
    approver: User,
    week_start_date: str,
    rejection_reason: str,
) -> WeeklyWorklogApprovalResponse:
    """Reject an intern's worklog for a given week."""
    record = get_or_create_approval_record(db, intern_id, week_start_date)
    
    now = datetime.now(timezone.utc).isoformat()
    record.status = "rejected"
    record.approver_id = approver.id
    record.approved_at = now  # Set to current time even for rejection for tracking
    record.rejection_reason = rejection_reason
    record.updated_at = now
    
    db.commit()
    db.refresh(record)
    
    return _approval_to_response(db, record)


def get_worklog_approval_status(
    db: Session,
    intern_id: int,
    week_start_date: str,
) -> WeeklyWorklogApprovalResponse:
    """Get the approval status of an intern's worklog."""
    record = get_or_create_approval_record(db, intern_id, week_start_date)
    return _approval_to_response(db, record)


def get_pending_approvals_for_batch(
    db: Session,
    batch_id: int,
    approver: User,
) -> list[WeeklyWorklogApprovalResponse]:
    """Get all pending worklog approvals for a batch that the approver is responsible for."""
    records = (
        db.query(WeeklyWorklogApproval)
        .join(User, User.id == WeeklyWorklogApproval.intern_id)
        .filter(
            User.batch_id == batch_id,
            WeeklyWorklogApproval.status == "pending",
        )
        .all()
    )
    
    return [_approval_to_response(db, record) for record in records]


def _approval_to_response(
    db: Session,
    record: WeeklyWorklogApproval,
) -> WeeklyWorklogApprovalResponse:
    """Convert a WeeklyWorklogApproval record to a response schema."""
    intern = db.query(User).filter(User.id == record.intern_id).first()
    approver = None
    if record.approver_id:
        approver = db.query(User).filter(User.id == record.approver_id).first()
    
    return WeeklyWorklogApprovalResponse(
        id=record.id,
        intern_id=record.intern_id,
        intern_name=intern.name if intern else "Unknown",
        gitlab_username=intern.gitlab_username or "N/A" if intern else "N/A",
        week_start_date=record.week_start_date,
        status=record.status,
        approver_id=record.approver_id,
        approver_name=approver.name if approver else None,
        approved_at=record.approved_at,
        rejection_reason=record.rejection_reason,
        created_at=record.created_at,
        updated_at=record.updated_at,
    )
