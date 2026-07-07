import os
from unittest.mock import MagicMock, patch

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

# pyrefly: ignore [missing-import]
from app.dependencies import get_current_user, get_db, get_gitlab_client

# pyrefly: ignore [missing-import]
from app.main import app
from internship_activity_tracker.infrastructure.database import Base
from internship_activity_tracker.infrastructure.models import User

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


@pytest.fixture
def api_client(session):
    app.dependency_overrides[get_db] = lambda: session
    app.dependency_overrides[get_gitlab_client] = lambda: MagicMock()
    client = TestClient(app)
    try:
        yield client
    finally:
        app.dependency_overrides.clear()


def test_leaderboard_admin_access_only(api_client, session):
    admin = User(name="Admin User", corpus_username="admin_user", role="admin")
    mentor = User(name="Mentor User", corpus_username="mentor_user", role="mentor")
    intern = User(name="Intern User", corpus_username="intern_user", role="intern")
    session.add_all([admin, mentor, intern])
    session.flush()

    # Admin access allowed
    app.dependency_overrides[get_current_user] = lambda: admin
    with patch(
        "internship_activity_tracker.application.leaderboard_service.batch_engine.process_batch_users"
    ) as mock_batch:
        mock_batch.return_value = []
        resp = api_client.get("/api/leaderboard/institutions/inst-1/members")
        assert resp.status_code == 200

    # Mentor access forbidden
    app.dependency_overrides[get_current_user] = lambda: mentor
    resp = api_client.get("/api/leaderboard/institutions/inst-1/members")
    assert resp.status_code == 403

    # Intern access forbidden
    app.dependency_overrides[get_current_user] = lambda: intern
    resp = api_client.get("/api/leaderboard/institutions/inst-1/members")
    assert resp.status_code == 403


def test_leaderboard_normal_ranking(api_client, session):
    admin = User(name="Admin User", corpus_username="admin_user", role="admin")
    session.add(admin)
    session.flush()

    u1 = User(
        name="Intern One",
        corpus_username="intern1",
        role="intern",
        institution_id="swecha",
        gitlab_username="gl_intern1",
    )
    u2 = User(
        name="Intern Two",
        corpus_username="intern2",
        role="intern",
        institution_id="swecha",
        gitlab_username="gl_intern2",
    )
    u3 = User(
        name="Intern Three",
        corpus_username="intern3",
        role="intern",
        institution_id="other",
        gitlab_username="gl_intern3",
    )
    session.add_all([u1, u2, u3])
    session.flush()

    app.dependency_overrides[get_current_user] = lambda: admin

    mock_results = [
        {
            "username": "gl_intern1",
            "status": "Success",
            "data": {
                "commit_stats": {"total": 10, "morning_commits": 6, "afternoon_commits": 4},
                "mr_stats": {"total": 2, "merged": 1, "opened": 1, "closed": 0, "assigned": 0},
                "issue_stats": {"total": 3, "closed": 2, "assigned": 1},
                "groups": ["group1"],
            },
        },
        {
            "username": "gl_intern2",
            "status": "Success",
            "data": {
                "commit_stats": {"total": 20, "morning_commits": 10, "afternoon_commits": 10},
                "mr_stats": {"total": 4, "merged": 3, "opened": 1, "closed": 0, "assigned": 0},
                "issue_stats": {"total": 5, "closed": 4, "assigned": 1},
                "groups": ["group1", "group2"],
            },
        },
    ]

    with patch(
        "internship_activity_tracker.application.leaderboard_service.batch_engine.process_batch_users"
    ) as mock_batch:
        mock_batch.return_value = mock_results
        resp = api_client.get("/api/leaderboard/institutions/swecha/members")
        assert resp.status_code == 200
        data = resp.json()
        assert "members" in data
        members = data["members"]
        assert len(members) == 2
        # Sorted descending by score: gl_intern2 should be first, gl_intern1 second
        assert members[0]["username"] == "gl_intern2"
        assert members[0]["score"] == 55
        assert members[1]["username"] == "gl_intern1"
        assert members[1]["score"] == 25

        mock_batch.assert_called_once()
        # Verify the usernames passed in. Order doesn't matter, so sort them.
        called_usernames = mock_batch.call_args[0][1]
        assert sorted(called_usernames) == ["gl_intern1", "gl_intern2"]


def test_leaderboard_empty_institution(api_client, session):
    admin = User(name="Admin User", corpus_username="admin_user", role="admin")
    session.add(admin)
    session.flush()

    app.dependency_overrides[get_current_user] = lambda: admin

    with patch(
        "internship_activity_tracker.application.leaderboard_service.batch_engine.process_batch_users"
    ) as mock_batch:
        resp = api_client.get("/api/leaderboard/institutions/empty_inst/members")
        assert resp.status_code == 200
        data = resp.json()
        assert data["members"] == []
        mock_batch.assert_not_called()


def test_leaderboard_invalid_institution_id(api_client, session):
    admin = User(name="Admin User", corpus_username="admin_user", role="admin")
    session.add(admin)
    session.flush()

    app.dependency_overrides[get_current_user] = lambda: admin

    resp = api_client.get("/api/leaderboard/institutions/nonexistent/members")
    assert resp.status_code == 200
    assert resp.json()["members"] == []


def test_leaderboard_date_filtering(api_client, session):
    admin = User(name="Admin User", corpus_username="admin_user", role="admin")
    u1 = User(
        name="Intern One",
        corpus_username="intern1",
        role="intern",
        institution_id="swecha",
        gitlab_username="gl_intern1",
    )
    session.add_all([admin, u1])
    session.flush()

    app.dependency_overrides[get_current_user] = lambda: admin

    with patch(
        "internship_activity_tracker.application.leaderboard_service.batch_engine.process_batch_users"
    ) as mock_batch:
        mock_batch.return_value = []
        resp = api_client.get(
            "/api/leaderboard/institutions/swecha/members",
            params={"since": "2026-06-01T00:00:00Z", "until": "2026-06-30T23:59:59Z"},
        )
        assert resp.status_code == 200
        mock_batch.assert_called_once()
        kwargs = mock_batch.call_args.kwargs
        assert kwargs["since"] == "2026-06-01T00:00:00Z"
        assert kwargs["until"] == "2026-06-30T23:59:59Z"
