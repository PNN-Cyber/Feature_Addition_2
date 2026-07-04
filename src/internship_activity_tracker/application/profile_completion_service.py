from __future__ import annotations

from sqlalchemy import select
from sqlalchemy.orm import Session

from internship_activity_tracker.application.batch_service import get_batch
from internship_activity_tracker.infrastructure.models import User

REQUIRED_FIELDS: tuple[str, ...] = (
    "gitlab_username",
    "global_username",
    "global_email",
    "date_of_joining",
)


def _intern_completion(user: User) -> dict:
    fields = {name: bool(getattr(user, name)) for name in REQUIRED_FIELDS}
    filled = sum(fields.values())
    return {
        "id": user.id,
        "name": user.name,
        "corpus_username": user.corpus_username,
        "completion_percent": round(filled / len(REQUIRED_FIELDS) * 100, 2),
        "is_complete": filled == len(REQUIRED_FIELDS),
        "fields": fields,
        "missing_gitlab_username": not fields["gitlab_username"],
    }


def get_batch_completion(session: Session, actor: User, batch_id: int, *, incomplete_only: bool = False) -> dict:
    """Per-intern and batch-level profile completion status for a batch. Mentor/admin only."""
    batch = get_batch(session, actor, batch_id)
    interns = session.scalars(
        select(User).where(User.batch_id == batch_id, User.role == "intern").order_by(User.name)
    ).all()

    rows = [_intern_completion(user) for user in interns]
    fully_onboarded = sum(1 for row in rows if row["is_complete"])
    if incomplete_only:
        rows = [row for row in rows if not row["is_complete"]]

    return {
        "batch_id": batch.id,
        "batch_name": batch.name,
        "total_interns": len(interns),
        "fully_onboarded": fully_onboarded,
        "interns": rows,
    }
