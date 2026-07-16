import os
from unittest.mock import MagicMock, patch

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

from app.dependencies import get_current_user, get_db, get_gitlab_client  # pyrefly: ignore [missing-import]
from app.main import app  # pyrefly: ignore [missing-import]
from internship_activity_tracker.infrastructure.database import Base
from internship_activity_tracker.infrastructure.models import Batch, MentorBatch, Team, User

# Mark all tests in this file as dependent on DB availability.
pytestmark = pytest.mark.skipif(
    not os.environ.get("DATABASE_URL"), reason="PostgreSQL not reachable — set DATABASE_URL to a running instance"
)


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


@pytest.fixture()
def api_client(session):
    # Set get_db override to point to the test db session
    app.dependency_overrides[get_db] = lambda: session

    # Simple default mock user (admin)
    admin = User(name="Admin User", corpus_username="admin", role="admin")
    session.add(admin)
    session.flush()

    app.dependency_overrides[get_current_user] = lambda: admin
    app.dependency_overrides[get_gitlab_client] = lambda: MagicMock()

    client = TestClient(app)
    yield client
    app.dependency_overrides.clear()


def test_team_members_leaderboard_admin_success(session, api_client):
    # 1. Create a batch, a team, and some users
    batch = Batch(name="Batch A", start_date="2026-01-01", end_date="2026-12-31")
    session.add(batch)
    session.flush()

    team = Team(name="Team Alpha", batch_id=batch.id, start_date="2026-01-01")
    session.add(team)
    session.flush()

    user1 = User(
        name="Alice",
        corpus_username="alice",
        gitlab_username="alice_gl",
        role="intern",
        team_id=team.id,
        batch_id=batch.id,
    )
    user2 = User(
        name="Bob", corpus_username="bob", gitlab_username="bob_gl", role="intern", team_id=team.id, batch_id=batch.id
    )
    session.add_all([user1, user2])
    session.flush()

    # 2. Mock process_batch_users to return fake GitLab activity stats
    mock_results = [
        {
            "username": "alice_gl",
            "status": "Success",
            "data": {
                "user": {"name": "Alice"},
                "commit_stats": {"total": 10},
                "mr_stats": {"total": 5, "merged": 3},
                "issue_stats": {"closed": 2},
                "total_time_spent_seconds": 3600,
            },
        },
        {
            "username": "bob_gl",
            "status": "Success",
            "data": {
                "user": {"name": "Bob"},
                "commit_stats": {"total": 20},
                "mr_stats": {"total": 10, "merged": 6},
                "issue_stats": {"closed": 4},
                "total_time_spent_seconds": 7200,
            },
        },
    ]

    with patch(
        "internship_activity_tracker.application.leaderboard_service.batch_engine.process_batch_users",
        return_value=mock_results,
    ) as mock_process:
        response = api_client.get(f"/api/leaderboard/teams/{team.id}/members")
        assert response.status_code == 200
        data = response.json()

        # Verify both members are present and sorted descending by score
        # Bob score = 20 * 1 + 6 * 5 + 10 * 2 + 4 * 3 = 20 + 30 + 20 + 12 = 82
        # Alice score = 10 * 1 + 3 * 5 + 5 * 2 + 2 * 3 = 10 + 15 + 10 + 6 = 41
        assert len(data) == 2
        assert data[0]["username"] == "bob_gl"
        assert data[0]["score"] == 82
        assert data[1]["username"] == "alice_gl"
        assert data[1]["score"] == 41

        mock_process.assert_called_once()


def test_team_members_leaderboard_mentor_access(session, api_client):
    # Create batch, team, mentor, and interns
    batch = Batch(name="Batch A", start_date="2026-01-01", end_date="2026-12-31")
    session.add(batch)
    session.flush()

    team = Team(name="Team Alpha", batch_id=batch.id, start_date="2026-01-01")
    session.add(team)
    session.flush()

    mentor = User(name="Mentor M", corpus_username="mentor_m", role="mentor")
    session.add(mentor)
    session.flush()

    # Assign mentor to batch
    mentor_batch = MentorBatch(mentor_id=mentor.id, batch_id=batch.id)
    session.add(mentor_batch)
    session.flush()

    user1 = User(
        name="Alice",
        corpus_username="alice",
        gitlab_username="alice_gl",
        role="intern",
        team_id=team.id,
        batch_id=batch.id,
    )
    session.add(user1)
    session.flush()

    # Override current user as this mentor
    app.dependency_overrides[get_current_user] = lambda: mentor

    mock_results = [
        {
            "username": "alice_gl",
            "status": "Success",
            "data": {
                "user": {"name": "Alice"},
                "commit_stats": {"total": 10},
                "mr_stats": {"total": 5, "merged": 3},
                "issue_stats": {"closed": 2},
                "total_time_spent_seconds": 3600,
            },
        }
    ]

    with patch(
        "internship_activity_tracker.application.leaderboard_service.batch_engine.process_batch_users",
        return_value=mock_results,
    ):
        response = api_client.get(f"/api/leaderboard/teams/{team.id}/members")
        assert response.status_code == 200
        assert len(response.json()) == 1


def test_team_members_leaderboard_mentor_forbidden(session, api_client):
    # Mentor without batch access
    batch = Batch(name="Batch A", start_date="2026-01-01", end_date="2026-12-31")
    session.add(batch)
    session.flush()

    team = Team(name="Team Alpha", batch_id=batch.id, start_date="2026-01-01")
    session.add(team)
    session.flush()

    mentor = User(name="Mentor Other", corpus_username="mentor_other", role="mentor")
    session.add(mentor)
    session.flush()

    app.dependency_overrides[get_current_user] = lambda: mentor

    response = api_client.get(f"/api/leaderboard/teams/{team.id}/members")
    assert response.status_code == 403
    assert "access to this team's batch" in response.json()["detail"]


def test_team_members_leaderboard_intern_default_forbidden(session, api_client):
    # Interns should be forbidden by default
    batch = Batch(name="Batch A", start_date="2026-01-01", end_date="2026-12-31")
    session.add(batch)
    session.flush()

    team = Team(name="Team Alpha", batch_id=batch.id, start_date="2026-01-01")
    session.add(team)
    session.flush()

    intern = User(
        name="Alice",
        corpus_username="alice",
        gitlab_username="alice_gl",
        role="intern",
        team_id=team.id,
        batch_id=batch.id,
    )
    session.add(intern)
    session.flush()

    app.dependency_overrides[get_current_user] = lambda: intern
    import internship_activity_tracker.application.leaderboard_service as ls

    with patch.object(ls, "PEER_VISIBILITY_ENABLED", False):
        response = api_client.get(f"/api/leaderboard/teams/{team.id}/members")
        assert response.status_code == 403
        assert "peer visibility is disabled" in response.json()["detail"]


def test_team_members_leaderboard_intern_visibility_when_enabled(session, api_client):
    # When enabled, interns of the team should have access, but interns of other teams should not
    batch = Batch(name="Batch A", start_date="2026-01-01", end_date="2026-12-31")
    session.add(batch)
    session.flush()

    team1 = Team(name="Team Alpha", batch_id=batch.id, start_date="2026-01-01")
    team2 = Team(name="Team Beta", batch_id=batch.id, start_date="2026-01-01")
    session.add_all([team1, team2])
    session.flush()

    intern_alpha = User(
        name="Alice",
        corpus_username="alice",
        gitlab_username="alice_gl",
        role="intern",
        team_id=team1.id,
        batch_id=batch.id,
    )
    intern_beta = User(
        name="Bob", corpus_username="bob", gitlab_username="bob_gl", role="intern", team_id=team2.id, batch_id=batch.id
    )
    session.add_all([intern_alpha, intern_beta])
    session.flush()

    import internship_activity_tracker.application.leaderboard_service as ls

    with patch.object(ls, "PEER_VISIBILITY_ENABLED", True):
        # 1. Accessing own team
        app.dependency_overrides[get_current_user] = lambda: intern_alpha
        mock_results = [
            {
                "username": "alice_gl",
                "status": "Success",
                "data": {
                    "user": {"name": "Alice"},
                    "commit_stats": {"total": 10},
                    "mr_stats": {"total": 5, "merged": 3},
                    "issue_stats": {"closed": 2},
                    "total_time_spent_seconds": 3600,
                },
            }
        ]
        with patch(
            "internship_activity_tracker.application.leaderboard_service.batch_engine.process_batch_users",
            return_value=mock_results,
        ):
            response = api_client.get(f"/api/leaderboard/teams/{team1.id}/members")
            assert response.status_code == 200
            assert len(response.json()) == 1

        # 2. Accessing other team
        response2 = api_client.get(f"/api/leaderboard/teams/{team2.id}/members")
        assert response2.status_code == 403
        assert "not a member of this team" in response2.json()["detail"]


def test_team_members_leaderboard_not_found(session, api_client):
    response = api_client.get("/api/leaderboard/teams/9999/members")
    assert response.status_code == 404
    assert "Team not found" in response.json()["detail"]
