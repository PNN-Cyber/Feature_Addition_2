from __future__ import annotations

from datetime import date, timedelta

from sqlalchemy import select
from sqlalchemy.orm import Session, selectinload

from internship_activity_tracker.application.access import can_access_batch, mentor_batch_ids, require_admin
from internship_activity_tracker.application.exceptions import ConflictError, ForbiddenError, NotFoundError
from internship_activity_tracker.application.serializers import holiday_to_dict, leave_request_to_dict
from internship_activity_tracker.infrastructure.models import Holiday, LeaveRequest, User

LEAVE_TYPES = {"privileged", "sick"}

# ponytail: fixed annual allocation, no carryover — the allocation policy and
# carryover rules are still open questions on the issue. Bump these (or move
# to a per-batch policy table) once that's decided.
ANNUAL_ALLOCATION = {"privileged": 12, "sick": 8}


def _leave_days(start_date: str, end_date: str, half_day: bool, holiday_dates: set[str]) -> float:
    if half_day:
        return 0.0 if start_date in holiday_dates else 0.5
    total = 0.0
    current = date.fromisoformat(start_date)
    end = date.fromisoformat(end_date)
    while current <= end:
        if current.isoformat() not in holiday_dates:
            total += 1.0
        current += timedelta(days=1)
    return total


def _holiday_dates(session: Session, year: int) -> set[str]:
    rows = session.scalars(select(Holiday.date).where(Holiday.date.like(f"{year}-%"))).all()
    return set(rows)


def _load_leave(session: Session, leave_id: int) -> LeaveRequest:
    leave = session.scalar(
        select(LeaveRequest)
        .options(selectinload(LeaveRequest.user), selectinload(LeaveRequest.reviewer))
        .where(LeaveRequest.id == leave_id)
    )
    if leave is None:
        raise NotFoundError("Leave request not found.")
    return leave


def _visible_user_ids(session: Session, actor: User, batch_id: int | None) -> list[int] | None:
    """Returns the user IDs the actor may see leave requests for, or None for "no restriction"."""
    if actor.role == "admin":
        if batch_id is None:
            return None
        return list(session.scalars(select(User.id).where(User.batch_id == batch_id)).all())
    if actor.role == "mentor":
        allowed_batches = set(mentor_batch_ids(session, actor))
        if batch_id is not None:
            if batch_id not in allowed_batches:
                raise ForbiddenError("You do not have access to this batch.")
            allowed_batches = {batch_id}
        if not allowed_batches:
            return []
        return list(session.scalars(select(User.id).where(User.batch_id.in_(allowed_batches))).all())
    return [actor.id]


def get_leave_balance(session: Session, actor: User, user_id: int | None = None, year: int | None = None) -> dict:
    target_id = actor.id if user_id is None else user_id
    if target_id != actor.id:
        target = session.get(User, target_id)
        if target is None:
            raise NotFoundError(f"User {target_id} not found.")
        if actor.role == "admin":
            pass
        elif actor.role == "mentor" and target.batch_id is not None and can_access_batch(session, actor, target.batch_id):
            pass
        else:
            raise ForbiddenError("You do not have access to this user's leave balance.")

    year = year or date.today().year
    holiday_dates = _holiday_dates(session, year)
    approved = session.scalars(
        select(LeaveRequest).where(
            LeaveRequest.user_id == target_id,
            LeaveRequest.status == "approved",
            LeaveRequest.start_date.like(f"{year}-%"),
        )
    ).all()

    taken = {"privileged": 0.0, "sick": 0.0}
    for leave in approved:
        taken[leave.leave_type] += _leave_days(leave.start_date, leave.end_date, leave.half_day, holiday_dates)

    return {
        "user_id": target_id,
        "year": year,
        "privileged_allocated": float(ANNUAL_ALLOCATION["privileged"]),
        "privileged_taken": taken["privileged"],
        "privileged_remaining": float(ANNUAL_ALLOCATION["privileged"]) - taken["privileged"],
        "sick_allocated": float(ANNUAL_ALLOCATION["sick"]),
        "sick_taken": taken["sick"],
        "sick_remaining": float(ANNUAL_ALLOCATION["sick"]) - taken["sick"],
    }


def create_leave_request(
    session: Session,
    actor: User,
    *,
    leave_type: str,
    start_date: str,
    end_date: str,
    half_day: bool = False,
    reason: str | None = None,
) -> dict:
    if actor.role != "intern":
        raise ForbiddenError("Only interns can apply for leave.")
    if leave_type not in LEAVE_TYPES:
        raise ConflictError(f"leave_type must be one of: {', '.join(sorted(LEAVE_TYPES))}.")
    if end_date < start_date:
        raise ConflictError("end_date cannot be before start_date.")
    if half_day and start_date != end_date:
        raise ConflictError("Half-day leave must have the same start_date and end_date.")

    leave = LeaveRequest(
        user_id=actor.id,
        leave_type=leave_type,
        start_date=start_date,
        end_date=end_date,
        half_day=half_day,
        reason=(reason or "").strip() or None,
        status="pending",
        created_at=date.today().isoformat(),
    )
    session.add(leave)
    session.flush()
    return leave_request_to_dict(_load_leave(session, leave.id))


def list_leave_requests(
    session: Session,
    actor: User,
    *,
    status: str | None = None,
    user_id: int | None = None,
    batch_id: int | None = None,
) -> list[dict]:
    visible = _visible_user_ids(session, actor, batch_id)
    if visible is not None and not visible:
        return []

    query = select(LeaveRequest).options(selectinload(LeaveRequest.user), selectinload(LeaveRequest.reviewer))
    if visible is not None:
        query = query.where(LeaveRequest.user_id.in_(visible))
    if user_id is not None:
        if visible is not None and user_id not in visible:
            raise ForbiddenError("You do not have access to this user's leave requests.")
        query = query.where(LeaveRequest.user_id == user_id)
    if status is not None:
        query = query.where(LeaveRequest.status == status)
    query = query.order_by(LeaveRequest.id.desc())

    rows = session.scalars(query).all()
    return [leave_request_to_dict(row) for row in rows]


def get_leave_request(session: Session, actor: User, leave_id: int) -> dict:
    leave = _load_leave(session, leave_id)
    if actor.role == "intern" and leave.user_id != actor.id:
        raise ForbiddenError("You do not have access to this leave request.")
    if actor.role == "mentor" and not (leave.user.batch_id and can_access_batch(session, actor, leave.user.batch_id)):
        raise ForbiddenError("You do not have access to this leave request.")
    return leave_request_to_dict(leave)


def review_leave_request(session: Session, actor: User, leave_id: int, *, approve: bool) -> dict:
    if actor.role not in ("mentor", "admin"):
        raise ForbiddenError("Only mentors and admins can review leave requests.")
    leave = _load_leave(session, leave_id)
    if actor.role == "mentor" and not (leave.user.batch_id and can_access_batch(session, actor, leave.user.batch_id)):
        raise ForbiddenError("You do not have access to this leave request.")
    if leave.status != "pending":
        raise ConflictError("This leave request has already been reviewed.")

    leave.status = "approved" if approve else "rejected"
    leave.reviewed_by = actor.id
    leave.reviewed_at = date.today().isoformat()
    session.flush()
    return leave_request_to_dict(_load_leave(session, leave_id))


def list_holidays(session: Session, year: int | None = None) -> list[dict]:
    query = select(Holiday).order_by(Holiday.date)
    if year is not None:
        query = query.where(Holiday.date.like(f"{year}-%"))
    return [holiday_to_dict(row) for row in session.scalars(query).all()]


def create_holiday(session: Session, actor: User, *, date_str: str, name: str) -> dict:
    require_admin(actor)
    if session.scalar(select(Holiday).where(Holiday.date == date_str)) is not None:
        raise ConflictError("A holiday already exists on this date.")
    holiday = Holiday(date=date_str, name=name.strip())
    session.add(holiday)
    session.flush()
    return holiday_to_dict(holiday)


def update_holiday(
    session: Session, actor: User, holiday_id: int, *, date_str: str | None = None, name: str | None = None
) -> dict:
    require_admin(actor)
    holiday = session.get(Holiday, holiday_id)
    if holiday is None:
        raise NotFoundError("Holiday not found.")
    if date_str is not None and date_str != holiday.date:
        if session.scalar(select(Holiday).where(Holiday.date == date_str, Holiday.id != holiday_id)) is not None:
            raise ConflictError("A holiday already exists on this date.")
        holiday.date = date_str
    if name is not None:
        holiday.name = name.strip()
    session.flush()
    return holiday_to_dict(holiday)


def delete_holiday(session: Session, actor: User, holiday_id: int) -> None:
    require_admin(actor)
    holiday = session.get(Holiday, holiday_id)
    if holiday is None:
        raise NotFoundError("Holiday not found.")
    session.delete(holiday)
