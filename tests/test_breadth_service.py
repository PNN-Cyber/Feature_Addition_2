"""Integration tests for breadth_service.

These tests require a running PostgreSQL instance (DATABASE_URL).
They are skipped automatically when the DB is unreachable (see conftest.py).
"""

from __future__ import annotations

import os

import pytest
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

from internship_activity_tracker.application.batch_service import create_batch
from internship_activity_tracker.application.breadth_service import get_org_activity_breadth
from internship_activity_tracker.application.exceptions import ForbiddenError, NotFoundError
from internship_activity_tracker.infrastructure.database import Base
from internship_activity_tracker.infrastructure.models import MentorBatch, User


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


def _make_user(session, name, role="intern", **kw):
    u = User(name=name, corpus_username=name.lower(), role=role, **kw)
    session.add(u)
    session.flush()
    return u


class TestOrgActivityBreadth:
    def test_always_zero_for_self(self, session):
        alice = _make_user(session, "Alice")
        result = get_org_activity_breadth(session, alice)
        assert result["user_id"] == alice.id
        assert result["hackathon_participations"] == 0
        assert result["distinct_activity_keys"] == []
        assert result["distinct_org_activities_participated"] == 0

    def test_admin_can_view_others(self, session):
        admin = _make_user(session, "Admin", role="admin")
        alice = _make_user(session, "Alice")
        result = get_org_activity_breadth(session, admin, user_id=alice.id)
        assert result["user_id"] == alice.id

    def test_intern_cannot_view_others(self, session):
        alice = _make_user(session, "Alice")
        bob = _make_user(session, "Bob")
        with pytest.raises(ForbiddenError):
            get_org_activity_breadth(session, alice, user_id=bob.id)

    def test_mentor_with_batch_access_can_view(self, session):
        admin = _make_user(session, "Admin", role="admin")
        batch = create_batch(session, admin, name="Summer 2026", start_date=None, end_date=None)
        mentor = _make_user(session, "Mentor", role="mentor", batch_id=batch["id"])
        session.add(MentorBatch(mentor_id=mentor.id, batch_id=batch["id"]))
        intern = _make_user(session, "Intern", batch_id=batch["id"])
        session.flush()

        result = get_org_activity_breadth(session, mentor, user_id=intern.id)
        assert result["user_id"] == intern.id

    def test_mentor_without_batch_access_rejected(self, session):
        admin = _make_user(session, "Admin", role="admin")
        batch = create_batch(session, admin, name="Summer 2026", start_date=None, end_date=None)
        mentor = _make_user(session, "Mentor", role="mentor")  # no batch access
        intern = _make_user(session, "Intern", batch_id=batch["id"])
        session.flush()

        with pytest.raises(ForbiddenError):
            get_org_activity_breadth(session, mentor, user_id=intern.id)

    def test_nonexistent_user_raises(self, session):
        admin = _make_user(session, "Admin", role="admin")
        with pytest.raises(NotFoundError):
            get_org_activity_breadth(session, admin, user_id=99999)
