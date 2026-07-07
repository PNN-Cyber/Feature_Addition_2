from __future__ import annotations

from datetime import date, datetime
from typing import Any

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from internship_activity_tracker.application.access import require_admin
from internship_activity_tracker.application.exceptions import NotFoundError
from internship_activity_tracker.infrastructure.models import Batch, ProgramHealthSnapshot, Team, User

BATCH_GROWTH = "batch_growth"


def _snapshot_to_dict(snapshot: ProgramHealthSnapshot, *, team_count: int | None = None) -> dict[str, Any]:
    return {
        "id": snapshot.id,
        "metric_key": snapshot.metric_key,
        "scope_type": snapshot.scope_type,
        "scope_id": snapshot.scope_id,
        "period_start": snapshot.period_start,
        "period_end": snapshot.period_end,
        "value": float(snapshot.value) if snapshot.value is not None else None,
        "team_count": team_count,
        "computed_at": snapshot.computed_at,
    }


def compute_batch_growth(
    session: Session,
    actor: User,
    *,
    batch_id: int | None,
    period_start: date,
    period_end: date,
) -> dict[str, Any]:
    """Compute and store (or refresh) a batch_growth snapshot for a batch or org-wide."""
    require_admin(actor)

    if batch_id is not None:
        batch = session.get(Batch, batch_id)
        if batch is None:
            raise NotFoundError("Batch not found.")
        intern_count = session.scalar(
            select(func.count(User.id)).where(User.batch_id == batch_id, User.role == "intern")
        )
        team_count = session.scalar(select(func.count(Team.id)).where(Team.batch_id == batch_id))
        scope_type = "batch"
        scope_id = batch_id
    else:
        intern_count = session.scalar(
            select(func.count(User.id)).where(User.role == "intern", User.batch_id.is_not(None))
        )
        team_count = session.scalar(select(func.count(Team.id)))
        scope_type = "org"
        scope_id = None

    existing = session.scalar(
        select(ProgramHealthSnapshot).where(
            ProgramHealthSnapshot.metric_key == BATCH_GROWTH,
            ProgramHealthSnapshot.scope_type == scope_type,
            ProgramHealthSnapshot.scope_id == scope_id,
            ProgramHealthSnapshot.period_start == period_start,
            ProgramHealthSnapshot.period_end == period_end,
        )
    )
    if existing is not None:
        existing.value = intern_count
        existing.computed_at = datetime.utcnow()
        snapshot = existing
    else:
        snapshot = ProgramHealthSnapshot(
            metric_key=BATCH_GROWTH,
            scope_type=scope_type,
            scope_id=scope_id,
            period_start=period_start,
            period_end=period_end,
            value=intern_count,
            computed_at=datetime.utcnow(),
        )
        session.add(snapshot)

    session.flush()
    return _snapshot_to_dict(snapshot, team_count=team_count)


def get_batch_growth_trend(
    session: Session,
    actor: User,
    *,
    batch_id: int | None = None,
) -> list[dict[str, Any]]:
    """Admin-only: list stored batch_growth snapshots, optionally filtered to one batch."""
    require_admin(actor)

    query = select(ProgramHealthSnapshot).where(ProgramHealthSnapshot.metric_key == BATCH_GROWTH)
    if batch_id is not None:
        query = query.where(ProgramHealthSnapshot.scope_type == "batch", ProgramHealthSnapshot.scope_id == batch_id)
    query = query.order_by(ProgramHealthSnapshot.period_start.asc())

    snapshots = session.scalars(query).all()
    results = []
    for snapshot in snapshots:
        team_count = None
        if snapshot.scope_type == "batch" and snapshot.scope_id is not None:
            team_count = session.scalar(select(func.count(Team.id)).where(Team.batch_id == snapshot.scope_id))
        elif snapshot.scope_type == "org":
            team_count = session.scalar(select(func.count(Team.id)))
        results.append(_snapshot_to_dict(snapshot, team_count=team_count))
    return results