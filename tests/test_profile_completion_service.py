import os

import pytest
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

from internship_activity_tracker.application import profile_completion_service
from internship_activity_tracker.application.exceptions import ForbiddenError
from internship_activity_tracker.infrastructure.database import Base
from internship_activity_tracker.infrastructure.models import Batch, MentorBatch, User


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


# ── Helpers ────────────────────────────────────────────────────────────────────


def _make_admin(session, username: str = "admin") -> User:
    u = User(name="Admin", corpus_username=username, role="admin")
    session.add(u)
    session.flush()
    return u


def _make_mentor(session, username: str = "mentor1") -> User:
    u = User(name="Mentor", corpus_username=username, role="mentor")
    session.add(u)
    session.flush()
    return u


def _make_batch(session, name: str = "Batch A") -> Batch:
    b = Batch(name=name)
    session.add(b)
    session.flush()
    return b


def _make_intern(session, batch: Batch, *, username: str, complete: bool) -> User:
    u = User(
        name=username.title(),
        corpus_username=username,
        role="intern",
        batch_id=batch.id,
        gitlab_username=f"{username}_gl" if complete else None,
        global_username=f"{username}_gh" if complete else None,
        global_email=f"{username}@gmail.com" if complete else None,
        date_of_joining="2025-06-01" if complete else None,
    )
    session.add(u)
    session.flush()
    return u


# ── get_batch_completion ────────────────────────────────────────────────────────


def test_complete_intern_is_100_percent(session):
    admin = _make_admin(session)
    batch = _make_batch(session)
    _make_intern(session, batch, username="alice", complete=True)

    result = profile_completion_service.get_batch_completion(session, admin, batch.id)

    assert result["interns"][0]["completion_percent"] == 100.0
    assert result["interns"][0]["is_complete"] is True
    assert result["interns"][0]["missing_gitlab_username"] is False


def test_missing_gitlab_username_only_gives_three_quarters(session):
    admin = _make_admin(session)
    batch = _make_batch(session)
    intern = _make_intern(session, batch, username="bob", complete=True)
    intern.gitlab_username = None
    session.flush()

    result = profile_completion_service.get_batch_completion(session, admin, batch.id)
    row = result["interns"][0]

    assert row["completion_percent"] == 75.0
    assert row["is_complete"] is False
    assert row["missing_gitlab_username"] is True
    assert row["fields"]["global_username"] is True


def test_incomplete_only_filter_excludes_complete_interns(session):
    admin = _make_admin(session)
    batch = _make_batch(session)
    _make_intern(session, batch, username="complete_alice", complete=True)
    _make_intern(session, batch, username="incomplete_bob", complete=False)

    result = profile_completion_service.get_batch_completion(session, admin, batch.id, incomplete_only=True)

    assert len(result["interns"]) == 1
    assert result["interns"][0]["corpus_username"] == "incomplete_bob"


def test_batch_summary_counts_fully_onboarded(session):
    admin = _make_admin(session)
    batch = _make_batch(session)
    _make_intern(session, batch, username="alice", complete=True)
    _make_intern(session, batch, username="bob", complete=True)
    _make_intern(session, batch, username="carol", complete=False)

    result = profile_completion_service.get_batch_completion(session, admin, batch.id)

    assert result["total_interns"] == 3
    assert result["fully_onboarded"] == 2
    # incomplete_only filter must not affect the summary counts
    filtered = profile_completion_service.get_batch_completion(session, admin, batch.id, incomplete_only=True)
    assert filtered["total_interns"] == 3
    assert filtered["fully_onboarded"] == 2


def test_forbidden_for_mentor_not_assigned_to_batch(session):
    mentor = _make_mentor(session)
    batch = _make_batch(session)
    _make_intern(session, batch, username="alice", complete=True)

    with pytest.raises(ForbiddenError):
        profile_completion_service.get_batch_completion(session, mentor, batch.id)


def test_batch_filtering_only_returns_requested_batch(session):
    mentor = _make_mentor(session)
    batch_a = _make_batch(session, "Batch A")
    batch_b = _make_batch(session, "Batch B")
    _make_intern(session, batch_a, username="alice", complete=True)
    _make_intern(session, batch_b, username="bob", complete=True)
    session.add(MentorBatch(mentor_id=mentor.id, batch_id=batch_a.id))
    session.flush()
    session.refresh(mentor)

    result = profile_completion_service.get_batch_completion(session, mentor, batch_a.id)

    assert result["total_interns"] == 1
    assert result["interns"][0]["corpus_username"] == "alice"
