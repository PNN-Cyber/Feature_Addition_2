import os

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

# pyrefly: ignore [missing-import]
from app.dependencies import get_db, get_gitlab_client, require_mentor_or_admin

# pyrefly: ignore [missing-import]
from app.main import app
from internship_activity_tracker.application import leaderboard_service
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


def _raw_result(username: str, *, commits: int) -> dict:
    return {
        "username": username,
        "status": "Success",
        "data": {
            "commit_stats": {"total": commits, "morning_commits": commits, "afternoon_commits": 0},
            "mr_stats": {"total": 0, "merged": 0, "opened": 0, "closed": 0, "assigned": 0},
            "issue_stats": {"total": 0, "closed": 0, "assigned": 0},
            "groups": [],
        },
    }


def test_rank_team_members_endpoint_returns_ranked_members(session, monkeypatch):
    batch = Batch(name="Batch A")
    session.add(batch)
    session.flush()
    team = Team(name="Team A", batch_id=batch.id, start_date="2026-01-01")
    session.add(team)
    session.flush()
    mentor = User(name="Mentor", corpus_username="mentor", role="mentor")
    alice = User(
        name="Alice",
        corpus_username="alice",
        gitlab_username="alice_gl",
        role="intern",
        batch_id=batch.id,
        team_id=team.id,
    )
    bob = User(
        name="Bob",
        corpus_username="bob",
        gitlab_username="bob_gl",
        role="intern",
        batch_id=batch.id,
        team_id=team.id,
    )
    session.add_all([mentor, alice, bob])
    session.flush()
    session.add(MentorBatch(mentor_id=mentor.id, batch_id=batch.id))
    session.flush()
    session.refresh(mentor)
    seen = {}

    def fake_process_batch_users(client, usernames, **kwargs):
        seen.update(kwargs)
        assert set(usernames) == {"alice_gl", "bob_gl"}
        return [_raw_result("alice_gl", commits=2), _raw_result("bob_gl", commits=5)]

    monkeypatch.setattr(leaderboard_service.batch_engine, "process_batch_users", fake_process_batch_users)
    app.dependency_overrides[get_db] = lambda: session
    app.dependency_overrides[get_gitlab_client] = lambda: object()
    app.dependency_overrides[require_mentor_or_admin] = lambda: mentor
    client = TestClient(app)
    try:
        response = client.get(
            f"/api/leaderboard/teams/{team.id}/members",
            params={"since": "2025-06-01T00:00:00Z", "until": "2025-06-30T23:59:59Z"},
        )
    finally:
        app.dependency_overrides.clear()

    assert response.status_code == 200
    assert response.json() == [
        {
            "username": "bob_gl",
            "status": "Success",
            "total_commits": 5,
            "morning_commits": 5,
            "afternoon_commits": 0,
            "mr_created": 0,
            "mr_merged": 0,
            "mr_open": 0,
            "mr_closed": 0,
            "mr_assigned": 0,
            "issues_raised": 0,
            "issues_closed": 0,
            "issues_assigned": 0,
            "groups": 0,
            "score": 5,
            "error": None,
            "rank": 1,
            "member_id": str(bob.id),
            "name": "Bob",
        },
        {
            "username": "alice_gl",
            "status": "Success",
            "total_commits": 2,
            "morning_commits": 2,
            "afternoon_commits": 0,
            "mr_created": 0,
            "mr_merged": 0,
            "mr_open": 0,
            "mr_closed": 0,
            "mr_assigned": 0,
            "issues_raised": 0,
            "issues_closed": 0,
            "issues_assigned": 0,
            "groups": 0,
            "score": 2,
            "error": None,
            "rank": 2,
            "member_id": str(alice.id),
            "name": "Alice",
        },
    ]
    assert seen["since"] == "2025-06-01T00:00:00Z"
    assert seen["until"] == "2025-06-30T23:59:59Z"
