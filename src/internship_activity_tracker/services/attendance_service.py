from datetime import datetime
from sqlalchemy.orm import Session

from internship_activity_tracker.infrastructure.models import Attendance, User


def check_in(db: Session, corpus_username: str) -> Attendance:
    """Create an attendance record for user login (check‑in)."""
    user = db.query(User).filter(User.corpus_username == corpus_username).first()
    if not user:
        raise ValueError(f"User with corpus_username '{corpus_username}' not found")
    now = datetime.utcnow()
    attendance = Attendance(
        user_id=user.id,
        login_time=now,
        logout_time=None,
        date=now.date().isoformat(),
    )
    db.add(attendance)
    db.commit()
    db.refresh(attendance)
    return attendance


def check_out(db: Session, corpus_username: str) -> Attendance:
    """Mark logout (check‑out) for the latest attendance without logout_time."""
    user = db.query(User).filter(User.corpus_username == corpus_username).first()
    if not user:
        raise ValueError(f"User with corpus_username '{corpus_username}' not found")
    attendance = (
        db.query(Attendance)
        .filter(Attendance.user_id == user.id, Attendance.logout_time.is_(None))
        .order_by(Attendance.login_time.desc())
        .first()
    )
    if not attendance:
        raise ValueError(f"No active attendance record for user '{corpus_username}'")
    attendance.logout_time = datetime.utcnow()
    db.commit()
    db.refresh(attendance)
    return attendance
