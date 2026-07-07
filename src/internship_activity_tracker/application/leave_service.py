# pyright: reportMissingImports=false, reportUnknownVariableType=false, reportUnknownMemberType=false, reportUnknownArgumentType=false, reportUnknownParameterType=false
from datetime import date, timedelta
from typing import Any, Dict, List

from sqlalchemy import select
from sqlalchemy.orm import Session

from internship_activity_tracker.application.access import require_role
from internship_activity_tracker.application.exceptions import AppError, ForbiddenError, NotFoundError
from internship_activity_tracker.infrastructure.models import Batch, Holiday, LeaveRequest, User


def calculate_working_days(start_date_str: str, end_date_str: str, holidays: List[str]) -> int:
    """Calculates working days between two dates, skipping weekends and public holidays."""
    start = date.fromisoformat(start_date_str)
    end = date.fromisoformat(end_date_str)

    if start > end:
        return 0

    days = 0
    current = start
    while current <= end:
        # 5 and 6 are Saturday and Sunday
        if current.weekday() < 5 and current.isoformat() not in holidays:
            days += 1
        current += timedelta(days=1)
    return days


def get_leave_balance(session: Session, user: User) -> Dict[str, Any]:
    """Calculates how many days an intern gets, uses, and has left."""
    if not user.batch_id:
        return {"total_allocated": 0, "used": 0, "remaining": 0}

    batch = session.scalar(select(Batch).where(Batch.id == user.batch_id))
    if not batch or not batch.start_date or not batch.end_date:
        return {"total_allocated": 0, "used": 0, "remaining": 0}

    # Calculate internship duration in weeks
    duration_days = (date.fromisoformat(batch.end_date) - date.fromisoformat(batch.start_date)).days + 1
    duration_weeks = duration_days / 7.0

    # 1 day per 4 weeks, 2 days per 6 weeks
    if duration_weeks >= 6:
        total_allocated = 2
    elif duration_weeks >= 4:
        total_allocated = 1
    else:
        total_allocated = 0

    # Get all public holidays to skip them
    holiday_dates = [h.date for h in session.scalars(select(Holiday)).all()]  # type: ignore

    # Sum up all used days from APPROVED requests
    approved_requests = session.scalars(
        select(LeaveRequest).where(LeaveRequest.user_id == user.id, LeaveRequest.status == "approved")
    ).all()

    used_days = sum(calculate_working_days(req.start_date, req.end_date, holiday_dates) for req in approved_requests)

    return {"total_allocated": total_allocated, "used": used_days, "remaining": total_allocated - used_days}


def apply_for_leave(session: Session, actor: User, start_date: str, end_date: str, reason: str) -> Dict[str, Any]:
    """Allows an intern to ask for time off."""
    require_role(actor, "intern")

    # Must apply at least 1 day in advance!
    if start_date <= date.today().isoformat():
        raise AppError("Leave must be applied at least 1 day in advance.", status_code=400)

    balance = get_leave_balance(session, actor)
    holiday_dates = [h.date for h in session.scalars(select(Holiday)).all()]
    requested_days = calculate_working_days(start_date, end_date, holiday_dates)

    if requested_days == 0:
        raise AppError("Requested date range contains no working days.", status_code=400)

    if balance["remaining"] < requested_days:
        raise AppError(f"Insufficient balance. You have {balance['remaining']} days left.", status_code=400)

    leave = LeaveRequest(user_id=actor.id, start_date=start_date, end_date=end_date, reason=reason, status="pending")
    session.add(leave)
    session.commit()

    # In a full system, you would send an email/notification to mentors here!

    return {"id": leave.id, "status": leave.status}


def review_leave(session: Session, actor: User, leave_id: int, status: str) -> Dict[str, Any]:
    """Allows a mentor/admin to approve or reject."""
    if actor.role == "intern":
        raise ForbiddenError("Interns cannot review leaves.")

    leave = session.scalar(select(LeaveRequest).where(LeaveRequest.id == leave_id))
    if not leave:
        raise NotFoundError("Leave request not found.")

    if status not in ["approved", "rejected"]:
        raise AppError("Invalid status.", status_code=400)

    leave.status = status
    session.commit()
    return {"id": leave.id, "status": leave.status}
