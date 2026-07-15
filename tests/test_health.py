"""Tests for the public /api/health endpoint."""

from __future__ import annotations

import pytest
from fastapi.testclient import TestClient

from app.dependencies import (  # pyrefly: ignore [missing-import]
    get_optional_current_user,
    get_optional_gitlab_identity,
)
from app.main import app  # pyrefly: ignore [missing-import]
from internship_activity_tracker.infrastructure.models import User


@pytest.fixture
def api_client() -> TestClient:  # pyrefly: ignore [bad-return]
    client = TestClient(app)
    try:
        yield client
    finally:
        app.dependency_overrides.clear()


def test_health_check_without_any_auth_returns_200(api_client: TestClient) -> None:
    """A load balancer probe with no cookies/tokens must not get a 401."""
    response = api_client.get("/api/health")

    assert response.status_code == 200
    body = response.json()
    assert body["status"] == "ok"
    assert body["connected"] is False
    assert body["role"] is None
    assert body["user"] is None


def test_health_check_with_auth_reports_connection_details(api_client: TestClient) -> None:
    app.dependency_overrides[get_optional_current_user] = lambda: User(
        id=1, name="Alice", corpus_username="alice", role="mentor"
    )
    app.dependency_overrides[get_optional_gitlab_identity] = lambda: {
        "id": 42,
        "username": "alice-gitlab",
        "name": "Alice",
        "avatar_url": "https://example.com/avatar.png",
    }

    response = api_client.get("/api/health")

    assert response.status_code == 200
    body = response.json()
    assert body["connected"] is True
    assert body["role"] == "mentor"
    assert body["user"]["username"] == "alice-gitlab"
