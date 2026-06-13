from __future__ import annotations

from dataclasses import dataclass
from datetime import date

from sqlalchemy import select
from sqlalchemy.orm import Session

from internship_activity_tracker.infrastructure.models import Batch


DEFAULT_BATCH_NAME = "Local Test Batch"


@dataclass(slots=True)
class SeedStats:
    batch_created: bool = False


def seed_frontend_csvs(
    session: Session,
    *,
    batch_name: str = DEFAULT_BATCH_NAME,
) -> SeedStats:
    stats = SeedStats()
    batch = session.scalar(select(Batch).where(Batch.name == batch_name))
    if batch is None:
        batch = Batch(
            name=batch_name,
            date=date.today().isoformat(),
            start_date=None,
            end_date=None,
        )
        session.add(batch)
        session.flush()
        stats.batch_created = True
    return stats
