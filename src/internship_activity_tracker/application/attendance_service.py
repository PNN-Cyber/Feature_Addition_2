"""
Service layer for QR-based attendance scanning (#134).

Overview
────────
The internship team (mentor/admin) scans an intern's QR code to record a
login/logout event. Attendance is witnessed, not self-reported — the actor
performing the scan must be mentor/admin, never the intern being scanned.

One row per (user, date) in the `attendance` table (see #19's schema).
Each scan fills in the relevant column for today's row, creating the row
on first scan of the day.

Sequencing rules (mirrors the discipline #126 already specifies for lunch):
    • logout requires a prior login that day
    • a second login requires an intervening logout
    • (lunch_start/lunch_end are wired here for #126, but not yet exposed
      via the event_type validation until that issue lands)
"""

from datetime import date, datetime
from typing import Literal

from sqlalchemy import select
from sqlalchemy.orm import Session

from ..infrastructure.models import Attendance, User
from .exceptions import ConflictError, ForbiddenError, NotFoundError

EventType = Literal["login", "logout"]

SCANNER_ROLES = {"mentor", "admin"}


def _today_key() -> str:
    return date.today().isoformat()


def _now_iso() -> str:
    return datetime.now().isoformat(timespec="seconds")


def _require_scanner(actor: User) -> None:
    if actor.role not in SCANNER_ROLES:
        raise ForbiddenError("Only mentor/admin can perform an attendance scan.")


def _resolve_user(session: Session, qr_payload: str) -> User:
    """
    Resolve the decoded QR payload back to a User.

    Placeholder until #133 (QR generation) lands: the payload is assumed to
    be the intern's corpus_username, since that's already a unique, stable
    identifier on User. #133 can encode corpus_username directly into the
    QR code without requiring any change here.
    """
    user = session.scalar(select(User).where(User.corpus_username == qr_payload))
    if user is None:
        raise NotFoundError("No user found for the scanned QR code.")
    return user


def _get_or_create_today_record(session: Session, user_id: int, date_key: str) -> Attendance:
    record = session.scalar(
        select(Attendance).where(Attendance.user_id == user_id, Attendance.date == date_key)
    )
    if record is None:
        record = Attendance(user_id=user_id, date=date_key)
        session.add(record)
        session.flush()
    return record


def record_scan(
    session: Session,
    actor: User,
    qr_payload: str,
    event_type: EventType,
) -> dict:
    """
    Record a login or logout scan against today's attendance record.

    Raises
    ──────
    ForbiddenError  — actor is not mentor/admin
    NotFoundError   — qr_payload doesn't resolve to a known user
    ConflictError   — scan violates login/logout ordering
    """
    _require_scanner(actor)
    target_user = _resolve_user(session, qr_payload)

    date_key = _today_key()
    record = _get_or_create_today_record(session, target_user.id, date_key)

    if event_type == "login":
        if record.login_time is not None and record.logout_time is None:
            raise ConflictError("A login is already recorded without an intervening logout.")
        record.login_time = _now_iso()
        record.logout_time = None  # allow a fresh login/logout pair within the same day
        record.recorded_by_login = actor.id

    elif event_type == "logout":
        if record.login_time is None:
            raise ConflictError("Cannot record a logout with no prior login today.")
        if record.logout_time is not None:
            raise ConflictError("A logout is already recorded for the current login.")
        record.logout_time = _now_iso()
        record.recorded_by_logout = actor.id

    session.commit()

    return {
        "user_id": target_user.id,
        "corpus_username": target_user.corpus_username,
        "date": record.date,
        "event_type": event_type,
        "login_time": record.login_time,
        "logout_time": record.logout_time,
    }
