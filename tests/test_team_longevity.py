import os
from datetime import date, timedelta

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

from app.dependencies import get_current_user, get_db  # pyrefly: ignore [missing-import]
from app.main import app  # pyrefly: ignore [missing-import]
from internship_activity_tracker.application.auth_service import sync_user_from_corpus
from internship_activity_tracker.application.batch_service import create_batch
from internship_activity_tracker.application.team_longevity_service import get_team_longevity_for_batch
from internship_activity_tracker.infrastructure.database import Base
from internship_activity_tracker.infrastructure.models import MentorBatch, Team, TeamMembership, User

pytestmark = pytest.mark.usefixtures("session")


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
def admin(session):
    user = User(name="Admin", corpus_username="admin", role="admin")
    session.add(user)
    session.flush()
    return user


@pytest.fixture()
def mentor(session):
    user = User(name="Mentor", corpus_username="mentor", role="mentor")
    session.add(user)
    session.flush()
    return user


@pytest.fixture()
def intern(session):
    user = User(name="Intern", corpus_username="intern", role="intern")
    session.add(user)
    session.flush()
    return user


@pytest.fixture()
def api_client(session):
    app.dependency_overrides[get_db] = lambda: session
    client = TestClient(app)
    yield client
    app.dependency_overrides.clear()


def _make_batch(session, admin, name="Batch X"):
    b = create_batch(session, admin, name=name, start_date="2026-01-01", end_date="2026-12-31")
    from internship_activity_tracker.infrastructure.models import Batch

    return session.get(Batch, b["id"])


def _make_team(session, batch, name, start_date, end_date=None):
    team = Team(name=name, batch_id=batch.id, start_date=start_date, end_date=end_date)
    session.add(team)
    session.flush()
    return team


def _make_membership(session, user, team, joined_at, left_at=None):
    membership = TeamMembership(user_id=user.id, team_id=team.id, joined_at=joined_at, left_at=left_at)
    session.add(membership)
    session.flush()
    return membership


class TestTeamLongevityService:
    def test_empty_batch_returns_empty(self, session, admin):
        batch = _make_batch(session, admin)
        records = get_team_longevity_for_batch(session, batch.id)
        assert records == []

    def test_team_longevity_calculations(self, session, admin):
        batch = _make_batch(session, admin)
        today_str = date.today().isoformat()
        five_days_ago = (date.today() - timedelta(days=5)).isoformat()
        ten_days_ago = (date.today() - timedelta(days=10)).isoformat()

        # Team 1: Active team created 10 days ago. 1 active member, 1 left member.
        t1 = _make_team(session, batch, "Team A", ten_days_ago)
        u1 = sync_user_from_corpus(session, {"username": "user1", "full_name": "User One"})
        u2 = sync_user_from_corpus(session, {"username": "user2", "full_name": "User Two"})
        _make_membership(session, u1, t1, ten_days_ago, left_at=five_days_ago)
        _make_membership(session, u2, t1, five_days_ago, left_at=None)

        # Team 2: Closed team. Created 5 days ago, closed today. 2 members who both left.
        t2 = _make_team(session, batch, "Team B", five_days_ago, end_date=today_str)
        _make_membership(session, u1, t2, five_days_ago, left_at=today_str)
        _make_membership(session, u2, t2, five_days_ago, left_at=today_str)

        records = get_team_longevity_for_batch(session, batch.id)
        assert len(records) == 2

        # Sorted by start_date, name
        rec1 = records[0]
        assert rec1["team_name"] == "Team A"
        assert rec1["is_active"] is True
        assert rec1["lifespan_days"] == 11  # 10 days difference + 1 day
        assert rec1["total_members_joined"] == 2
        assert rec1["active_members"] == 1
        assert rec1["members_left"] == 1

        rec2 = records[1]
        assert rec2["team_name"] == "Team B"
        assert rec2["is_active"] is False
        assert rec2["lifespan_days"] == 6  # 5 days difference + 1 day
        assert rec2["total_members_joined"] == 2
        assert rec2["active_members"] == 0
        assert rec2["members_left"] == 2


class TestTeamLongevityAPI:
    def test_admin_access_succeeds(self, session, admin, api_client):
        batch = _make_batch(session, admin)
        _make_team(session, batch, "Team Alpha", "2026-06-01")

        app.dependency_overrides[get_current_user] = lambda: admin
        response = api_client.get(f"/api/batches/{batch.id}/team-longevity")
        assert response.status_code == 200
        data = response.json()
        assert "teams" in data
        assert len(data["teams"]) == 1
        assert data["teams"][0]["team_name"] == "Team Alpha"

    def test_mentor_assigned_succeeds(self, session, admin, mentor, api_client):
        batch = _make_batch(session, admin)
        _make_team(session, batch, "Team Beta", "2026-06-01")

        # Assign mentor to batch
        assignment = MentorBatch(mentor_id=mentor.id, batch_id=batch.id)
        session.add(assignment)
        session.flush()

        app.dependency_overrides[get_current_user] = lambda: mentor
        response = api_client.get(f"/api/batches/{batch.id}/team-longevity")
        assert response.status_code == 200
        data = response.json()
        assert len(data["teams"]) == 1
        assert data["teams"][0]["team_name"] == "Team Beta"

    def test_mentor_not_assigned_forbidden(self, session, admin, mentor, api_client):
        batch = _make_batch(session, admin)

        app.dependency_overrides[get_current_user] = lambda: mentor
        response = api_client.get(f"/api/batches/{batch.id}/team-longevity")
        assert response.status_code == 403

    def test_intern_forbidden(self, session, admin, intern, api_client):
        batch = _make_batch(session, admin)

        app.dependency_overrides[get_current_user] = lambda: intern
        response = api_client.get(f"/api/batches/{batch.id}/team-longevity")
        assert response.status_code == 403

    def test_non_existent_batch_not_found(self, session, admin, api_client):
        app.dependency_overrides[get_current_user] = lambda: admin
        response = api_client.get("/api/batches/99999/team-longevity")
        assert response.status_code == 404
