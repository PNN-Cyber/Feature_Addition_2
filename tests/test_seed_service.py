import os

import pytest
from sqlalchemy import create_engine, select
from sqlalchemy.orm import sessionmaker

from internship_activity_tracker.application.seed_service import (
    seed_all,  # pyrefly: ignore [missing-module-attribute]
    seed_batch,  # pyrefly: ignore [missing-module-attribute]
    seed_mentor_batch,  # pyrefly: ignore [missing-module-attribute]
    seed_teams,  # pyrefly: ignore [missing-module-attribute]
    seed_users,  # pyrefly: ignore [missing-module-attribute]
)
from internship_activity_tracker.infrastructure.database import Base
from internship_activity_tracker.infrastructure.models import Batch, MentorBatch, Team, TeamMembership, User

_TEAMS = [{"name": "Alpha"}, {"name": "Beta"}]
_USERS = [
    {
        "name": "Alice",
        "corpus_username": "alice",
        "gitlab_username": "alice_gl",
        "global_username": "Alice",
        "global_email": "alice@example.com",
        "date_of_joining": "2026-01-05",
        "institution_name": "Test University",
        "role": "intern",
        "team_name": "Alpha",
    },
    {
        "name": "Bob",
        "corpus_username": "bob",
        "gitlab_username": "bob_gl",
        "global_username": "Bob",
        "global_email": "bob@example.com",
        "date_of_joining": "2026-01-05",
        "institution_name": "Test University",
        "role": "admin",
        "team_name": "Beta",
    },
]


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


def test_seed_batch_creates_and_is_idempotent(session):
    batch, created = seed_batch(session, name="Test Batch", start_date="2026-01-05")
    assert created is True
    assert batch.id is not None

    _, created_again = seed_batch(session, name="Test Batch", start_date="2026-01-05")
    assert created_again is False
    assert session.query(Batch).count() == 1


def test_seed_teams_creates_teams(session):
    batch, _ = seed_batch(session, name="Test Batch", start_date="2026-01-05")
    team_map = seed_teams(session, batch=batch, teams=_TEAMS)

    assert len(team_map) == 2
    assert "Alpha" in team_map and "Beta" in team_map
    assert session.query(Team).count() == 2


def test_seed_teams_is_idempotent(session):
    batch, _ = seed_batch(session, name="Test Batch", start_date="2026-01-05")
    seed_teams(session, batch=batch, teams=_TEAMS)
    seed_teams(session, batch=batch, teams=_TEAMS)
    assert session.query(Team).count() == 2


def test_seed_users_creates_users_and_memberships(session):
    batch, _ = seed_batch(session, name="Test Batch", start_date="2026-01-05")
    team_map = seed_teams(session, batch=batch, teams=_TEAMS)
    stats = seed_users(session, batch=batch, team_map=team_map, users=_USERS)

    assert stats.users_created == 2
    assert stats.users_skipped == 0
    assert session.query(User).count() == 2
    assert session.query(TeamMembership).count() == 2

    alice = session.scalar(select(User).where(User.corpus_username == "alice"))
    assert alice.role == "intern"
    assert alice.batch_id == batch.id
    assert alice.team_id == team_map["Alpha"].id


def test_seed_users_is_idempotent(session):
    batch, _ = seed_batch(session, name="Test Batch", start_date="2026-01-05")
    team_map = seed_teams(session, batch=batch, teams=_TEAMS)
    seed_users(session, batch=batch, team_map=team_map, users=_USERS)
    stats2 = seed_users(session, batch=batch, team_map=team_map, users=_USERS)

    assert stats2.users_created == 0
    assert stats2.users_skipped == 2
    assert session.query(User).count() == 2


def test_seed_mentor_batch(session):
    batch, _ = seed_batch(session, name="Test Batch", start_date="2026-01-05")
    team_map = seed_teams(session, batch=batch, teams=_TEAMS)
    seed_users(session, batch=batch, team_map=team_map, users=_USERS)

    created = seed_mentor_batch(session, batch=batch, mentor_corpus_usernames=["bob"])
    assert created == 1
    assert session.query(MentorBatch).count() == 1

    created_again = seed_mentor_batch(session, batch=batch, mentor_corpus_usernames=["bob"])
    assert created_again == 0
    assert session.query(MentorBatch).count() == 1


def test_seed_all_full_flow(session):
    stats = seed_all(
        session,
        batch_name="Full Batch",
        batch_start_date="2026-01-05",
        teams=_TEAMS,
        users=_USERS,
        mentor_corpus_usernames=["bob"],
    )

    assert stats.batch_created is True
    assert session.query(User).count() == 2
    assert session.query(Team).count() == 2
    assert session.query(TeamMembership).count() == 2
    assert session.query(MentorBatch).count() == 1


def test_seed_all_is_idempotent(session):
    kwargs = {
        "batch_name": "Full Batch",
        "batch_start_date": "2026-01-05",
        "teams": _TEAMS,
        "users": _USERS,
        "mentor_corpus_usernames": ["bob"],
    }
    seed_all(session, **kwargs)
    stats2 = seed_all(session, **kwargs)

    assert stats2.batch_created is False
    assert stats2.users_created == 0
    assert session.query(User).count() == 2
