import os
from datetime import date

import pytest
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

from internship_activity_tracker.application.exceptions import ForbiddenError
from internship_activity_tracker.application.program_health_service import (
    compute_returning_participant_rate,
)
from internship_activity_tracker.infrastructure.database import Base
from internship_activity_tracker.infrastructure.models import Batch, User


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


@pytest.fixture()
def admin(session):
    user = User(name="Admin", corpus_username="admin", role="admin")
    session.add(user)
    session.flush()
    return user


@pytest.fixture()
def intern(session):
    user = User(name="Intern", corpus_username="intern1", role="intern")
    session.add(user)
    session.flush()
    return user


class TestComputeReturningParticipantRate:
    def test_requires_admin(self, session, intern):
        with pytest.raises(ForbiddenError):
            compute_returning_participant_rate(session, intern, date(2026, 1, 1), date(2026, 12, 31))

    def test_zero_when_no_participants(self, session, admin):
        rate = compute_returning_participant_rate(session, admin, date(2026, 1, 1), date(2026, 12, 31))
        assert rate == 0.0

    def test_computes_rate_from_distinct_batch_ids(self, session, admin):
        batch_a = Batch(name="Batch A", start_date="2026-01-01", end_date="2026-06-30")
        batch_b = Batch(name="Batch B", start_date="2026-07-01", end_date="2026-12-31")
        session.add_all([batch_a, batch_b])
        session.flush()

        session.add(User(name="U1", corpus_username="u1", role="intern", batch_id=batch_a.id))
        session.add(User(name="U2", corpus_username="u2", role="intern", batch_id=batch_b.id))
        session.flush()

        rate = compute_returning_participant_rate(session, admin, date(2026, 1, 1), date(2026, 12, 31))
        assert rate == 0.0
