from unittest.mock import MagicMock, patch

import pytest
from fastapi.testclient import TestClient

from app.dependencies import get_current_user, get_db, get_gitlab_client  # pyrefly: ignore [missing-import]
from app.main import app  # pyrefly: ignore [missing-import]
from internship_activity_tracker.infrastructure.models import Batch, User


@pytest.fixture()
def api_client():
    # Setup dependency overrides for authentication, DB, and GitLab client
    app.dependency_overrides[get_current_user] = lambda: User(
        id=1, name="Mentor", corpus_username="mentor", role="mentor"
    )
    mock_db = MagicMock()
    app.dependency_overrides[get_db] = lambda: mock_db
    mock_gl = MagicMock()
    app.dependency_overrides[get_gitlab_client] = lambda: mock_gl

    client = TestClient(app)
    try:
        yield client, mock_db, mock_gl
    finally:
        app.dependency_overrides.clear()


def test_get_batch_mr_description_quality(api_client) -> None:
    client, mock_db, mock_gl = api_client

    mock_batch = Batch(id=1, name="Batch A")
    mock_users = [
        {"id": 1, "name": "User One", "gitlab_username": "user1"},
        {"id": 2, "name": "User Two", "gitlab_username": "user2"},
    ]

    # Mock user 1 MRs (improving trend)
    mr_user1 = [
        {"role": "Authored", "desc_score": 40, "quality": "Low", "created_at": "2026-07-01T12:00:00Z"},
        {"role": "Authored", "desc_score": 80, "quality": "High", "created_at": "2026-07-02T12:00:00Z"},
    ]

    # Mock user 2 MRs (stable trend)
    mr_user2 = [
        {"role": "Authored", "desc_score": 90, "quality": "High", "created_at": "2026-07-01T12:00:00Z"},
    ]

    def _mock_get_mrs(_client, username, since=None, until=None):
        if username == "user1":
            return mr_user1, {}
        return mr_user2, {}

    with (
        patch("internship_activity_tracker.application.batch_service.get_batch", return_value=mock_batch),
        patch("internship_activity_tracker.application.batch_service.list_batch_users", return_value=mock_users),
        patch(
            "internship_activity_tracker.infrastructure.gitlab.merge_requests.get_user_mrs_graphql",
            side_effect=_mock_get_mrs,
        ),
    ):
        response = client.get("/api/batches/1/mr-description-quality")
        assert response.status_code == 200
        data = response.json()

        # Batch averages
        # user1 = 60, user2 = 90. total score = (40 + 80) + 90 = 210. total mrs = 3. avg = 70.0
        assert data["summary"]["batch_average"] == 70.0
        assert len(data["summary"]["top_performers"]) == 2
        assert data["summary"]["top_performers"][0]["username"] == "user2"
        assert data["summary"]["top_performers"][0]["score"] == 90.0

        # Intern results
        # User 1 (improving trend: second half 80 vs first half 40 -> +40 diff)
        assert data["results"][0]["username"] == "user1"
        assert data["results"][0]["average_score"] == 60.0
        assert data["results"][0]["trend"] == "improving"
        assert data["results"][0]["distribution"]["high"] == 1
        assert data["results"][0]["distribution"]["low"] == 1

        # User 2 (stable trend: 1 MR total)
        assert data["results"][1]["username"] == "user2"
        assert data["results"][1]["average_score"] == 90.0
        assert data["results"][1]["trend"] == "stable"
