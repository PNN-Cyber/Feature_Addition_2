"""Attendance service – business logic for QR-based check-in / check-out."""

from __future__ import annotations

from datetime import date, datetime

from sqlalchemy import select
from sqlalchemy.orm import Session

from internship_activity_tracker.infrastructure.models import Attendance


def get_attendance_history(db: Session, user_id: int) -> list[Attendance]:
    """Return all attendance records for *user_id*, newest first."""
    stmt = select(Attendance).where(Attendance.user_id == user_id).order_by(Attendance.date.desc())
    return list(db.scalars(stmt).all())


def check_in_attendance(db: Session, user_id: int, qr_token: str) -> Attendance:
    """Record a check-in for today.  Raises if the user already checked in."""
    today = date.today()
    existing = db.scalars(select(Attendance).where(Attendance.user_id == user_id, Attendance.date == today)).first()
    if existing and existing.check_in_time is not None:
        raise ValueError("Already checked in today.")
    if existing:
        existing.check_in_time = datetime.now()
        existing.qr_token = qr_token
        db.commit()
        db.refresh(existing)
        return existing
    record = Attendance(
        user_id=user_id,
        date=today,
        check_in_time=datetime.now(),
        qr_token=qr_token,
    )
    db.add(record)
    db.commit()
    db.refresh(record)
    return record


def check_out_attendance(db: Session, user_id: int) -> Attendance:
    """Record a check-out for today.  Raises if no check-in exists."""
    today = date.today()
    record = db.scalars(select(Attendance).where(Attendance.user_id == user_id, Attendance.date == today)).first()
    if record is None or record.check_in_time is None:
        raise ValueError("You must check in before checking out.")
    if record.check_out_time is not None:
        raise ValueError("Already checked out today.")
    record.check_out_time = datetime.now()
    db.commit()
    db.refresh(record)
    return record


def mentor_scan_attendance(db: Session, mentor_id: int, qr_token: str) -> Attendance:
    """A mentor scans an intern's QR code to mark attendance.

    The *qr_token* is expected to encode the intern's user-id (simple demo
    implementation).  In production this would be a signed JWT or similar.
    """
    try:
        intern_id = int(qr_token)
    except (ValueError, TypeError) as exc:
        raise ValueError("Invalid QR token.") from exc
    record = check_in_attendance(db, intern_id, qr_token)
    record.scanned_by_id = mentor_id
    db.commit()
    db.refresh(record)
    return record
