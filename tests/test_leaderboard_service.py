import os

import pytest
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

from internship_activity_tracker.application import leaderboard_service
from internship_activity_tracker.application.exceptions import ForbiddenError
from internship_activity_tracker.infrastructure.database import Base
from internship_activity_tracker.infrastructure.models import Batch, MentorBatch, Team, User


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


def _make_admin(session) -> User:
    user = User(name="Admin", corpus_username="admin", role="admin")
    session.add(user)
    session.flush()
    return user


def _make_mentor(session, batch: Batch) -> User:
    user = User(name="Mentor", corpus_username="mentor", role="mentor")
    session.add(user)
    session.flush()
    session.add(MentorBatch(mentor_id=user.id, batch_id=batch.id))
    session.flush()
    session.refresh(user)
    return user


def _make_intern(session, batch: Batch, team: Team, name: str, corpus_username: str, gitlab_username: str) -> User:
    user = User(
        name=name,
        corpus_username=corpus_username,
        gitlab_username=gitlab_username,
        role="intern",
        batch_id=batch.id,
        team_id=team.id,
    )
    session.add(user)
    session.flush()
    return user


def _make_batch_and_team(session) -> tuple[Batch, Team]:
    batch = Batch(name="Batch A")
    session.add(batch)
    session.flush()
    team = Team(name="Team A", batch_id=batch.id, start_date="2026-01-01", end_date=None)
    session.add(team)
    session.flush()
    return batch, team


def _raw_result(username: str, *, commits: int, total_mrs: int, merged_mrs: int, closed_issues: int) -> dict:
    return {
        "username": username,
        "status": "Success",
        "data": {
            "commit_stats": {
                "total": commits,
                "morning_commits": commits,
                "afternoon_commits": 0,
            },
            "mr_stats": {
                "total": total_mrs,
                "merged": merged_mrs,
                "opened": total_mrs - merged_mrs,
                "closed": 0,
                "assigned": 0,
            },
            "issue_stats": {
                "total": closed_issues,
                "closed": closed_issues,
                "assigned": 0,
            },
            "groups": [],
        },
    }


def test_team_members_leaderboard_ranks_current_members(session, monkeypatch):
    batch, team = _make_batch_and_team(session)
    mentor = _make_mentor(session, batch)
    alice = _make_intern(session, batch, team, "Alice", "alice", "alice_gl")
    bob = _make_intern(session, batch, team, "Bob", "bob", "bob_gl")

    def fake_process_batch_users(client, usernames, **kwargs):
        assert set(usernames) == {"alice_gl", "bob_gl"}
        return [
            _raw_result("bob_gl", commits=5, total_mrs=2, merged_mrs=0, closed_issues=0),
            _raw_result("alice_gl", commits=3, total_mrs=1, merged_mrs=1, closed_issues=2),
        ]

    monkeypatch.setattr(leaderboard_service.batch_engine, "process_batch_users", fake_process_batch_users)

    rows = leaderboard_service.analyze_team_members(session, object(), mentor, team.id, since=None, until=None)

    assert rows[0]["rank"] == 1
    assert rows[0]["member_id"] == str(alice.id)
    assert rows[0]["name"] == "Alice"
    assert rows[0]["username"] == "alice_gl"
    assert rows[0]["score"] == 16
    assert rows[1]["rank"] == 2
    assert rows[1]["member_id"] == str(bob.id)


def test_team_members_leaderboard_sorts_descending(session, monkeypatch):
    batch, team = _make_batch_and_team(session)
    admin = _make_admin(session)
    _make_intern(session, batch, team, "Low", "low", "low_gl")
    _make_intern(session, batch, team, "High", "high", "high_gl")

    monkeypatch.setattr(
        leaderboard_service.batch_engine,
        "process_batch_users",
        lambda client, usernames, **kwargs: [
            _raw_result("low_gl", commits=1, total_mrs=0, merged_mrs=0, closed_issues=0),
            _raw_result("high_gl", commits=10, total_mrs=1, merged_mrs=1, closed_issues=1),
        ],
    )

    rows = leaderboard_service.analyze_team_members(session, object(), admin, team.id, since=None, until=None)

    assert [row["username"] for row in rows] == ["high_gl", "low_gl"]
    assert [row["rank"] for row in rows] == [1, 2]


def test_team_members_leaderboard_passes_date_filters(session, monkeypatch):
    batch, team = _make_batch_and_team(session)
    admin = _make_admin(session)
    _make_intern(session, batch, team, "Alice", "alice", "alice_gl")
    seen = {}

    def fake_process_batch_users(client, usernames, **kwargs):
        seen.update(kwargs)
        return [_raw_result("alice_gl", commits=1, total_mrs=0, merged_mrs=0, closed_issues=0)]

    monkeypatch.setattr(leaderboard_service.batch_engine, "process_batch_users", fake_process_batch_users)

    leaderboard_service.analyze_team_members(
        session,
        object(),
        admin,
        team.id,
        since="2025-06-01T00:00:00Z",
        until="2025-06-30T23:59:59Z",
    )

    assert seen["since"] == "2025-06-01T00:00:00Z"
    assert seen["until"] == "2025-06-30T23:59:59Z"


def test_team_members_leaderboard_rejects_intern(session):
    batch, team = _make_batch_and_team(session)
    intern = _make_intern(session, batch, team, "Alice", "alice", "alice_gl")

    with pytest.raises(ForbiddenError):
        leaderboard_service.analyze_team_members(session, object(), intern, team.id, since=None, until=None)


def test_team_members_leaderboard_empty_team(session, monkeypatch):
    _batch, team = _make_batch_and_team(session)
    admin = _make_admin(session)

    def fail_process_batch_users(client, usernames, **kwargs):
        raise AssertionError("GitLab should not be called for an empty team")

    monkeypatch.setattr(leaderboard_service.batch_engine, "process_batch_users", fail_process_batch_users)

    assert leaderboard_service.analyze_team_members(session, object(), admin, team.id, since=None, until=None) == []


def test_team_members_leaderboard_one_member(session, monkeypatch):
    batch, team = _make_batch_and_team(session)
    admin = _make_admin(session)
    alice = _make_intern(session, batch, team, "Alice", "alice", "alice_gl")

    monkeypatch.setattr(
        leaderboard_service.batch_engine,
        "process_batch_users",
        lambda client, usernames, **kwargs: [
            _raw_result("alice_gl", commits=2, total_mrs=1, merged_mrs=1, closed_issues=1),
        ],
    )

    rows = leaderboard_service.analyze_team_members(session, object(), admin, team.id, since=None, until=None)

    assert rows == [
        {
            "member_id": str(alice.id),
            "name": "Alice",
            "username": "alice_gl",
            "status": "Success",
            "total_commits": 2,
            "morning_commits": 2,
            "afternoon_commits": 0,
            "mr_created": 1,
            "mr_merged": 1,
            "mr_open": 0,
            "mr_closed": 0,
            "mr_assigned": 0,
            "issues_raised": 1,
            "issues_closed": 1,
            "issues_assigned": 0,
            "groups": 0,
            "score": 12,
            "rank": 1,
        }
    ]
