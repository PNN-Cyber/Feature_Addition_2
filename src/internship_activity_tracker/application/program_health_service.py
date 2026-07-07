from __future__ import annotations

from datetime import date

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from internship_activity_tracker.application.access import require_admin
from internship_activity_tracker.infrastructure.models import ProgramHealthSnapshot, User


def compute_returning_participant_rate(
    session: Session,
    actor: User,
    period_start: date,
    period_end: date,
) -> float:
    """
    Compute the returning-participant rate (issue #116).

    NOTE (documented limitation): `users.batch_id` only stores each user's
    *current* batch assignment — there is no historical batch-membership
    table (unlike `TeamMembership`, which preserves full team history).
    A user who was in Batch 1, left, and later joined Batch 3 will only
    ever show their most recent `batch_id` here.

    As an interim proxy, this counts corpus_username values that appear
    associated with more than one distinct batch across the *current*
    roster snapshot grouped by (corpus_username). This will under-count
    true returning participants whose batch_id has since changed again,
    or over time as users move between batches. Full accuracy requires a
    `batch_memberships` history table (tracked as follow-up work), similar
    to the existing `team_memberships` table.

    Only admins may call this (org-wide health data, per #113's access
    precedent following #99).
    """
    require_admin(actor)

    rows = session.execute(
        select(User.corpus_username, func.count(func.distinct(User.batch_id)))
        .where(User.batch_id.isnot(None))
        .group_by(User.corpus_username)
    ).all()

    total_participants = len(rows)
    if total_participants == 0:
        return 0.0

    returning_count = sum(1 for _corpus_username, distinct_batch_count in rows if distinct_batch_count > 1)

    return round((returning_count / total_participants) * 100, 2)


def store_returning_participant_rate_snapshot(
    session: Session,
    actor: User,
    period_start: date,
    period_end: date,
    scope_type: str = "org",
    scope_id: int | None = None,
) -> ProgramHealthSnapshot:
    """Compute and persist a returning_participant_rate snapshot for a period."""
    from datetime import datetime, timezone

    value = compute_returning_participant_rate(session, actor, period_start, period_end)

    snapshot = ProgramHealthSnapshot(
        metric_key="returning_participant_rate",
        scope_type=scope_type,
        scope_id=scope_id,
        period_start=period_start,
        period_end=period_end,
        value=value,
        computed_at=datetime.now(timezone.utc),
    )
    session.add(snapshot)
    session.commit()
    session.refresh(snapshot)
    return snapshot
