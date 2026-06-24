import os

import pytest
from sqlalchemy import create_engine, select
from sqlalchemy.orm import sessionmaker

from internship_activity_tracker.application.seed_service import DEFAULT_BATCH_NAME, seed_frontend_csvs
from internship_activity_tracker.infrastructure.database import Base
from internship_activity_tracker.infrastructure.models import Batch, Team, TeamMembership, User


@pytest.fixture()
def session():
    url = os.environ["DATABASE_URL"]
    engine = create_engine(url)
    Base.metadata.drop_all(engine)
    Base.metadata.create_all(engine)
    factory = sessionmaker(bind=engine, expire_on_commit=False)
    db = factory()
    yield db
    db.close()
    Base.metadata.drop_all(engine)
    engine.dispose()


def test_seed_frontend_csvs_creates_one_batch_idempotently(session):
    first = seed_frontend_csvs(session, batch_name=DEFAULT_BATCH_NAME)
    second = seed_frontend_csvs(session, batch_name=DEFAULT_BATCH_NAME)

    assert first.batch_created is True
    assert second.batch_created is False

    batches = session.scalars(select(Batch).where(Batch.name == DEFAULT_BATCH_NAME)).all()
    assert len(batches) == 1
    assert session.query(User).count() == 0
    assert session.query(Team).count() == 0
    assert session.query(TeamMembership).count() == 0


def test_seed_frontend_csvs_allows_batch_name_override(session):
    stats = seed_frontend_csvs(session, batch_name="Manual QA Batch")

    assert stats.batch_created is True
    batch = session.scalar(select(Batch).where(Batch.name == "Manual QA Batch"))
    assert batch is not None
