from __future__ import annotations

from datetime import date, datetime

from sqlalchemy import select, update
from sqlalchemy.orm import Session

from internship_activity_tracker.application.exceptions import AppError, NotFoundError
from internship_activity_tracker.infrastructure.models import Attendance, User


def _get_today() -> date:
    return date.today()


def _now() -> datetime:
    return datetime.utcnow()


def scan_login(session: Session, scanner: User, corpus_username: str) -> Attendance:
    target = session.scalar(select(User).where(User.corpus_username == corpus_username))
    if target is None:
        raise NotFoundError(f"User with corpus_username '{corpus_username}' not found.")

    today = _get_today()

    existing = session.scalar(
        select(Attendance).where(Attendance.user_id == target.id, Attendance.date == today)
    )

    if existing is None:
        record = Attendance(
            user_id=target.id,
            date=today,
            login_time=_now(),
            created_by=scanner.id,
            created_at=_now(),
            updated_at=_now(),
        )
        session.add(record)
        session.flush()
        return record

    if existing.login_time is not None:
        raise AppError(f"{target.name} already logged in today at {existing.login_time}.")

    existing.login_time = _now()
    existing.updated_at = _now()
    session.flush()
    return existing


def scan_logout(session: Session, scanner: User, corpus_username: str) -> Attendance:
    target = session.scalar(select(User).where(User.corpus_username == corpus_username))
    if target is None:
        raise NotFoundError(f"User with corpus_username '{corpus_username}' not found.")

    today = _get_today()

    existing = session.scalar(
        select(Attendance).where(Attendance.user_id == target.id, Attendance.date == today)
    )

    if existing is None:
        raise AppError(f"{target.name} has not logged in today. Cannot record logout without prior login.")

    if existing.logout_time is not None:
        raise AppError(f"{target.name} already logged out today at {existing.logout_time}.")

    existing.logout_time = _now()
    existing.updated_at = _now()
    session.flush()
    return existing


def get_attendance_for_user(session: Session, user_id: int) -> list[Attendance]:
    rows = session.scalars(
        select(Attendance).where(Attendance.user_id == user_id).order_by(Attendance.date.desc())
    )
    return list(rows)


def get_attendance_for_date(session: Session, target_date: date) -> list[Attendance]:
    rows = session.scalars(
        select(Attendance).where(Attendance.date == target_date).order_by(Attendance.user_id)
    )
    return list(rows)
