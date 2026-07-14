from __future__ import annotations

from datetime import date, datetime
from typing import Optional

from sqlalchemy import select
from sqlalchemy.orm import Session, selectinload

from internship_activity_tracker.application.access import require_role
from internship_activity_tracker.application.exceptions import ConflictError, ForbiddenError, NotFoundError
from internship_activity_tracker.infrastructure.models import AttendanceLog, User


def _get_user(session: Session, user_id: int) -> User:
    user = session.scalar(
        select(User).options(selectinload(User.batch), selectinload(User.team)).where(User.id == user_id)
    )
    if user is None:
        raise NotFoundError("User not found.")
    return user


def _ensure_can_access_intern(actor: User, target_user: User) -> None:
    """Check that the actor (mentor/admin) can access the target intern."""
    if actor.role == "admin":
        return
    if actor.role == "mentor":
        allowed = {assignment.batch_id for assignment in actor.mentor_batches}
        if target_user.batch_id not in allowed:
            raise ForbiddenError("You do not have access to this intern.")
        return
    raise ForbiddenError("Only mentors and admins can perform attendance actions.")


def _attendance_to_dict(record: AttendanceLog) -> dict:
    net_work_duration = ""

    if record.logout_time:
        worked = record.logout_time - record.login_time

        if record.lunch_start_time and record.lunch_end_time:
            worked -= record.lunch_end_time - record.lunch_start_time

        total_seconds = int(worked.total_seconds())

        hours = total_seconds // 3600
        minutes = (total_seconds % 3600) // 60

        net_work_duration = f"{hours:02}:{minutes:02}"

    return {
        "id": record.id,
        "user_id": record.user_id,
        "user_name": record.user.name if record.user else "",
        "corpus_username": record.user.corpus_username if record.user else "",
        "date": str(record.date),
        "login_time": record.login_time.isoformat() if record.login_time else "",
        "lunch_start_time": record.lunch_start_time.isoformat() if record.lunch_start_time else "",
        "lunch_end_time": record.lunch_end_time.isoformat() if record.lunch_end_time else "",
        "logout_time": record.logout_time.isoformat() if record.logout_time else "",
        "net_work_duration": net_work_duration,
        "scanned_by": record.scanned_by,
        "scanned_by_name": record.scanner.name if record.scanner else "",
    }


def check_in(session: Session, actor: User, target_user_id: int) -> dict:
    require_role(actor, "mentor", "admin")
    target = _get_user(session, target_user_id)
    _ensure_can_access_intern(actor, target)

    today = date.today()
    existing = session.scalar(
        select(AttendanceLog).where(
            AttendanceLog.user_id == target_user_id,
            AttendanceLog.date == today,
        )
    )
    if existing is not None:
        raise ConflictError(f"{target.name} is already checked in today at {existing.login_time.strftime('%H:%M')}.")

    now = datetime.now()
    record = AttendanceLog(
        user_id=target_user_id,
        date=today,
        login_time=now,
        scanned_by=actor.id,
    )
    session.add(record)
    session.flush()

    # Reload with relationships
    session.refresh(record, attribute_names=["user", "scanner"])

    return {
        "status": "ok",
        "message": f"Check-in recorded for {target.name} at {now.strftime('%H:%M')}.",
        "record": _attendance_to_dict(record),
    }


def check_out(session: Session, actor: User, target_user_id: int) -> dict:
    require_role(actor, "mentor", "admin")
    target = _get_user(session, target_user_id)
    _ensure_can_access_intern(actor, target)

    today = date.today()
    record = session.scalar(
        select(AttendanceLog)
        .options(selectinload(AttendanceLog.user), selectinload(AttendanceLog.scanner))
        .where(
            AttendanceLog.user_id == target_user_id,
            AttendanceLog.date == today,
        )
    )
    if record is None:
        raise ConflictError(f"{target.name} has not checked in today.")
    if record.logout_time is not None:
        raise ConflictError(f"{target.name} already checked out today at {record.logout_time.strftime('%H:%M')}.")

    now = datetime.now()
    if record.lunch_start_time is not None and now <= record.lunch_start_time:
        raise ConflictError("Check-out must be after lunch start.")
    if record.lunch_end_time is not None and now <= record.lunch_end_time:
        raise ConflictError("Check-out must be after lunch end.")

    record.logout_time = now

    if record.lunch_start_time and record.lunch_end_time and record.lunch_end_time < record.lunch_start_time:
        raise ConflictError("Lunch end must be after lunch start.")

    session.flush()

    return {
        "status": "ok",
        "message": f"Check-out recorded for {target.name} at {now.strftime('%H:%M')}.",
        "record": _attendance_to_dict(record),
    }


def lunch_start(session: Session, actor: User, target_user_id: int) -> dict:
    require_role(actor, "mentor", "admin")

    target = _get_user(session, target_user_id)
    _ensure_can_access_intern(actor, target)

    today = date.today()

    record = session.scalar(
        select(AttendanceLog)
        .options(
            selectinload(AttendanceLog.user),
            selectinload(AttendanceLog.scanner),
        )
        .where(
            AttendanceLog.user_id == target_user_id,
            AttendanceLog.date == today,
        )
    )

    if record is None:
        raise ConflictError(f"{target.name} has not checked in today.")

    if record.logout_time is not None:
        raise ConflictError("Cannot start lunch after check-out.")

    if record.lunch_start_time is not None:
        raise ConflictError("Lunch has already started.")

    now = datetime.now()

    if now <= record.login_time:
        raise ConflictError("Lunch must start after check-in.")

    record.lunch_start_time = now
    session.flush()
    session.refresh(record, attribute_names=["user", "scanner"])

    return {
        "status": "ok",
        "message": f"Lunch started for {target.name} at {now.strftime('%H:%M')}.",
        "record": _attendance_to_dict(record),
    }


def lunch_end(session: Session, actor: User, target_user_id: int) -> dict:
    require_role(actor, "mentor", "admin")

    target = _get_user(session, target_user_id)
    _ensure_can_access_intern(actor, target)

    today = date.today()

    record = session.scalar(
        select(AttendanceLog)
        .options(
            selectinload(AttendanceLog.user),
            selectinload(AttendanceLog.scanner),
        )
        .where(
            AttendanceLog.user_id == target_user_id,
            AttendanceLog.date == today,
        )
    )

    if record is None:
        raise ConflictError(f"{target.name} has not checked in today.")

    if record.lunch_start_time is None:
        raise ConflictError("Lunch has not started.")

    if record.lunch_end_time is not None:
        raise ConflictError("Lunch has already ended.")

    if record.logout_time is not None:
        raise ConflictError("Cannot end lunch after check-out.")

    now = datetime.now()

    if now <= record.lunch_start_time:
        raise ConflictError("Lunch end must be after lunch start.")

    record.lunch_end_time = now
    session.flush()
    session.refresh(record, attribute_names=["user", "scanner"])

    return {
        "status": "ok",
        "message": f"Lunch ended for {target.name} at {now.strftime('%H:%M')}.",
        "record": _attendance_to_dict(record),
    }


def get_today_attendance(session: Session, actor: User) -> dict:
    today = date.today()
    today_str = str(today)

    if actor.role == "intern":
        records = session.scalars(
            select(AttendanceLog)
            .options(selectinload(AttendanceLog.user), selectinload(AttendanceLog.scanner))
            .where(AttendanceLog.user_id == actor.id, AttendanceLog.date == today)
            .order_by(AttendanceLog.login_time)
        ).all()
    elif actor.role == "mentor":
        batch_ids = [assignment.batch_id for assignment in actor.mentor_batches]
        records = session.scalars(
            select(AttendanceLog)
            .options(selectinload(AttendanceLog.user), selectinload(AttendanceLog.scanner))
            .where(AttendanceLog.date == today)
            .where(AttendanceLog.user_id.in_(select(User.id).where(User.batch_id.in_(batch_ids))))
            .order_by(AttendanceLog.login_time)
        ).all()
    else:
        records = session.scalars(
            select(AttendanceLog)
            .options(selectinload(AttendanceLog.user), selectinload(AttendanceLog.scanner))
            .where(AttendanceLog.date == today)
            .order_by(AttendanceLog.login_time)
        ).all()

    return {
        "records": [_attendance_to_dict(r) for r in records],
        "total": len(records),
        "date": today_str,
    }


def get_user_attendance(
    session: Session,
    actor: User,
    target_user_id: int,
    start_date: Optional[date] = None,
    end_date: Optional[date] = None,
) -> dict:
    target = _get_user(session, target_user_id)

    if actor.role == "intern" and actor.id != target_user_id:
        raise ForbiddenError("You can only view your own attendance.")
    if actor.role == "mentor":
        _ensure_can_access_intern(actor, target)

    query = (
        select(AttendanceLog)
        .options(selectinload(AttendanceLog.user), selectinload(AttendanceLog.scanner))
        .where(AttendanceLog.user_id == target_user_id)
    )

    if start_date:
        query = query.where(AttendanceLog.date >= start_date)
    if end_date:
        query = query.where(AttendanceLog.date <= end_date)

    query = query.order_by(AttendanceLog.date.desc(), AttendanceLog.login_time.desc())
    records = session.scalars(query).all()

    return {
        "records": [_attendance_to_dict(r) for r in records],
        "total": len(records),
        "user_id": target_user_id,
        "user_name": target.name,
    }


def get_batch_attendance(
    session: Session,
    actor: User,
    batch_id: int,
    attendance_date: Optional[date] = None,
) -> dict:
    require_role(actor, "mentor", "admin")

    target_date = attendance_date or date.today()

    if actor.role == "mentor":
        allowed = {assignment.batch_id for assignment in actor.mentor_batches}
        if batch_id not in allowed:
            raise ForbiddenError("You do not have access to this batch.")

    records = session.scalars(
        select(AttendanceLog)
        .options(selectinload(AttendanceLog.user), selectinload(AttendanceLog.scanner))
        .where(AttendanceLog.date == target_date)
        .where(AttendanceLog.user_id.in_(select(User.id).where(User.batch_id == batch_id)))
        .order_by(AttendanceLog.login_time)
    ).all()

    return {
        "records": [_attendance_to_dict(r) for r in records],
        "total": len(records),
        "batch_id": batch_id,
        "date": str(target_date),
    }


def get_qr_payload(session: Session, actor: User, target_user_id: int) -> dict:
    if actor.id != target_user_id and actor.role not in ("mentor", "admin"):
        raise ForbiddenError("You can only view your own QR code.")

    target = _get_user(session, target_user_id)
    if actor.role == "mentor":
        _ensure_can_access_intern(actor, target)

    return {
        "data": {
            "user_id": target.id,
            "corpus_username": target.corpus_username,
        }
    }


def scan(session: Session, actor: User, target_user_id: int, event_type: str) -> dict:
    if event_type == "login":
        return check_in(session, actor, target_user_id)
    elif event_type == "lunch_start":
        return lunch_start(session, actor, target_user_id)
    elif event_type == "lunch_end":
        return lunch_end(session, actor, target_user_id)
    elif event_type == "logout":
        return check_out(session, actor, target_user_id)
    else:
        from internship_activity_tracker.application.exceptions import AppError

        raise AppError(f"Invalid event type: {event_type}", status_code=400)
