import os

import pytest
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

from internship_activity_tracker.application.standup_service import search_taggable_interns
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
    engine.dispose()


def _make_batch(session, name: str = "Batch A") -> Batch:
    b = Batch(name=name)
    session.add(b)
    session.flush()
    return b


def _make_intern(session, username: str, name: str = "Intern", batch: Batch | None = None) -> User:
    u = User(name=name, corpus_username=username, role="intern", batch_id=batch.id if batch else None)
    session.add(u)
    session.flush()
    return u


def _make_mentor(session, username: str = "mentor1") -> User:
    u = User(name="Mentor", corpus_username=username, role="mentor")
    session.add(u)
    session.flush()
    return u


def test_taggable_interns_returns_interns_from_all_batches(session):
    batch_a = _make_batch(session, "Batch A")
    batch_b = _make_batch(session, "Batch B")
    _make_intern(session, "alice", "Alice", batch_a)
    _make_intern(session, "bob", "Bob", batch_b)

    result = search_taggable_interns(session, "ali")

    assert len(result["users"]) == 1
    assert result["users"][0]["corpus_username"] == "alice"


def test_taggable_interns_excludes_non_intern_roles(session):
    batch = _make_batch(session)
    _make_intern(session, "intern1", "Intern One", batch)
    _make_mentor(session, "mentor1")

    result = search_taggable_interns(session, "mentor")

    assert len(result["users"]) == 0


def test_taggable_interns_excludes_empty_corpus_username(session):
    batch = _make_batch(session)
    u = User(name="No Username", corpus_username="", role="intern", batch_id=batch.id)
    session.add(u)
    session.flush()

    result = search_taggable_interns(session, "No Username")

    assert len(result["users"]) == 0


def test_taggable_interns_matches_name_and_corpus_username(session):
    batch = _make_batch(session)
    _make_intern(session, "sarah_dev", "Sarah", batch)
    _make_intern(session, "john_doe", "John", batch)

    name_result = search_taggable_interns(session, "sarah")
    username_result = search_taggable_interns(session, "john")
    no_match = search_taggable_interns(session, "zzzzz")

    assert len(name_result["users"]) == 1
    assert name_result["users"][0]["corpus_username"] == "sarah_dev"
    assert len(username_result["users"]) == 1
    assert username_result["users"][0]["name"] == "John"
    assert len(no_match["users"]) == 0


def test_taggable_interns_returns_compact_payload(session):
    batch = _make_batch(session, "Summer 2026")
    _make_intern(session, "test_user", "Test User", batch)

    result = search_taggable_interns(session, "test_user")

    user = result["users"][0]
    assert set(user.keys()) == {"id", "name", "corpus_username", "email", "batch_name", "team_name"}
    assert user["name"] == "Test User"
    assert user["corpus_username"] == "test_user"
    assert user["batch_name"] == "Summer 2026"


def test_taggable_interns_empty_query_returns_empty(session):
    result = search_taggable_interns(session, "")
    assert result == {"users": []}
