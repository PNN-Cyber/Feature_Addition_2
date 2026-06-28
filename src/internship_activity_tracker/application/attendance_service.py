from __future__ import annotations

from datetime import date, datetime
from typing import Optional, Sequence

from sqlalchemy import select
from sqlalchemy.orm import Session, selectinload

from internship_activity_tracker.application.access import require_role
from internship_activity_tracker.application.exceptions import ConflictError, ForbiddenError, NotFoundError
from internship_activity_tracker.infrastructure.models import AttendanceLog, User


def _get_user(session: Session, user_id: int) -> User:
    user = session.scalar(
        select(User)
        .options(selectinload(User.batch), selectinload(User.team))
        .where(User.id == user_id)
    )
    if user is None:
        raise NotFoundError("User not found.")
    return user


def _ensure_can_access_intern(session: Session, actor: User, target_user: User) -> None:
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
    return {
        "id": record.id,
        "user_id": record.user_id,
        "user_name": record.user.name if record.user else "",
        "corpus_username": record.user.corpus_username if record.user else "",
        "date": str(record.date),
        "login_time": record.login_time.isoformat() if record.login_time else "",
        "logout_time": record.logout_time.isoformat() if record.logout_time else "",
        "scanned_by": record.scanned_by,
        "scanned_by_name": record.scanner.name if record.scanner else "",
    }


def check_in(session: Session, actor: User, target_user_id: int) -> dict:
    require_role(actor, "mentor", "admin")
    target = _get_user(session, target_user_id)
    _ensure_can_access_intern(session, actor, target)

    today = date.today()
    existing = session.scalar(
        select(AttendanceLog).where(
            AttendanceLog.user_id == target_user_id,
            AttendanceLog.date == today,
        )
    )
    if existing is not None:
        raise ConflictError(
            f"{target.name} is already checked in today at {existing.login_time.strftime('%H:%M')}."
        )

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
    _ensure_can_access_intern(session, actor, target)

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
        raise ConflictError(
            f"{target.name} already checked out today at {record.logout_time.strftime('%H:%M')}."
        )

    now = datetime.now()
    record.logout_time = now
    session.flush()

    return {
        "status": "ok",
        "message": f"Check-out recorded for {target.name} at {now.strftime('%H:%M')}.",
        "record": _attendance_to_dict(record),
    }


def _fill_missing_logout(session: Session, records: Sequence[AttendanceLog]) -> None:
    """Set logout_time to 23:59:59 for records where logout is missing
    and the date is not today (auto-close previous days)."""
    today = date.today()
    for record in records:
        if record.logout_time is None and record.date < today:
            record.logout_time = datetime.combine(record.date, datetime.max.time())
            session.flush()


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
            .where(AttendanceLog.user_id.in_(
                select(User.id).where(User.batch_id.in_(batch_ids))
            ))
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
    start_date: Optional[str] = None,
    end_date: Optional[str] = None,
) -> dict:
    target = _get_user(session, target_user_id)

    if actor.role == "intern" and actor.id != target_user_id:
        raise ForbiddenError("You can only view your own attendance.")
    if actor.role == "mentor":
        _ensure_can_access_intern(session, actor, target)

    query = (
        select(AttendanceLog)
        .options(selectinload(AttendanceLog.user), selectinload(AttendanceLog.scanner))
        .where(AttendanceLog.user_id == target_user_id)
    )

    if start_date:
        query = query.where(AttendanceLog.date >= date.fromisoformat(start_date))
    if end_date:
        query = query.where(AttendanceLog.date <= date.fromisoformat(end_date))

    query = query.order_by(AttendanceLog.date.desc(), AttendanceLog.login_time.desc())
    records = session.scalars(query).all()

    _fill_missing_logout(session, records)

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
    date_str: Optional[str] = None,
) -> dict:
    require_role(actor, "mentor", "admin")

    target_date = date.fromisoformat(date_str) if date_str else date.today()
    date_str = str(target_date)

    if actor.role == "mentor":
        allowed = {assignment.batch_id for assignment in actor.mentor_batches}
        if batch_id not in allowed:
            raise ForbiddenError("You do not have access to this batch.")

    records = session.scalars(
        select(AttendanceLog)
        .options(selectinload(AttendanceLog.user), selectinload(AttendanceLog.scanner))
        .where(AttendanceLog.date == target_date)
        .where(AttendanceLog.user_id.in_(
            select(User.id).where(User.batch_id == batch_id)
        ))
        .order_by(AttendanceLog.login_time)
    ).all()

    _fill_missing_logout(session, records)

    return {
        "records": [_attendance_to_dict(r) for r in records],
        "total": len(records),
        "batch_id": batch_id,
        "date": date_str,
    }


def get_qr_payload(session: Session, actor: User, target_user_id: int) -> dict:
    if actor.id != target_user_id and actor.role not in ("mentor", "admin"):
        raise ForbiddenError("You can only view your own QR code.")

    target = _get_user(session, target_user_id)
    if actor.role == "mentor":
        _ensure_can_access_intern(session, actor, target)

    return {
        "data": {
            "user_id": target.id,
            "corpus_username": target.corpus_username,
        }
    }
