from sqlalchemy import create_engine, select
from sqlalchemy.orm import sessionmaker

from internship_activity_tracker.application.seed_service import DEFAULT_BATCH_NAME, seed_demo_data, seed_frontend_csvs
from internship_activity_tracker.infrastructure.database import Base
from internship_activity_tracker.infrastructure.models import Batch, MentorBatch, Team, TeamMembership, User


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


def test_seed_demo_data_creates_full_hierarchy_idempotently():
    session = make_session()

    # First run
    stats = seed_demo_data(session)
    assert stats.batch_created is True
    assert stats.users_created == 5
    assert stats.teams_created == 3
    assert stats.memberships_created == 4
    assert stats.mentor_assignments == 1

    # Verify counts in DB
    assert session.query(Batch).count() == 1
    assert session.query(User).count() == 5
    assert session.query(Team).count() == 3
    assert session.query(TeamMembership).count() == 4
    assert session.query(MentorBatch).count() == 1

    # Second run (idempotency)
    stats2 = seed_demo_data(session)
    assert stats2.batch_created is False
    assert stats2.users_created == 0
    assert stats2.teams_created == 0
    assert stats2.memberships_created == 0
    assert stats2.mentor_assignments == 0

    assert session.query(User).count() == 5
