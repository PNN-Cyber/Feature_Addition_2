from sqlalchemy import create_engine, select
from sqlalchemy.orm import sessionmaker

from internship_activity_tracker.application.seed_service import DEFAULT_BATCH_NAME, seed_frontend_csvs
from internship_activity_tracker.infrastructure.database import Base
from internship_activity_tracker.infrastructure.models import Batch, Team, TeamMembership, User


def make_session():
    engine = create_engine("sqlite:///:memory:")
    Base.metadata.create_all(engine)
    return sessionmaker(bind=engine, expire_on_commit=False)()


def test_seed_frontend_csvs_creates_one_batch_idempotently():
    session = make_session()

    first = seed_frontend_csvs(session, batch_name=DEFAULT_BATCH_NAME)
    second = seed_frontend_csvs(session, batch_name=DEFAULT_BATCH_NAME)

    assert first.batch_created is True
    assert second.batch_created is False

    batches = session.scalars(select(Batch).where(Batch.name == DEFAULT_BATCH_NAME)).all()
    assert len(batches) == 1
    assert session.query(User).count() == 0
    assert session.query(Team).count() == 0
    assert session.query(TeamMembership).count() == 0


def test_seed_frontend_csvs_allows_batch_name_override():
    session = make_session()

    stats = seed_frontend_csvs(session, batch_name="Manual QA Batch")

    assert stats.batch_created is True
    batch = session.scalar(select(Batch).where(Batch.name == "Manual QA Batch"))
    assert batch is not None
