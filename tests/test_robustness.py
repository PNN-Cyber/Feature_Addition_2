from __future__ import annotations

import os
from unittest import mock

import pytest
from fastapi.testclient import TestClient

from app.main import _build_cors_origins, app  # pyrefly: ignore [missing-import]
from internship_activity_tracker.infrastructure.database import resolve_database_url


@pytest.fixture
def client():
    return TestClient(app)


class TestHealthCheck:
    def test_health_is_public(self, client):
        response = client.get("/api/health")
        assert response.status_code == 200
        data = response.json()
        assert data["status"] == "ok"
        assert "gitlab_url" in data
        assert "authenticated" not in data

    def test_health_includes_request_id_header(self, client):
        response = client.get("/api/health")
        assert "x-request-id" in response.headers
        assert len(response.headers["x-request-id"]) > 0

    def test_health_preserves_provided_request_id(self, client):
        request_id = "test-request-id-123"
        response = client.get("/api/health", headers={"x-request-id": request_id})
        assert response.headers["x-request-id"] == request_id


class TestNotFoundHandler:
    def test_unknown_path_returns_json(self, client):
        response = client.get("/api/nonexistent-path")
        assert response.status_code == 404
        assert response.json()["detail"].startswith("Resource not found:")


class TestRequestSizeLimit:
    def test_oversized_payload_rejected(self, client):
        huge_body = "x" * (11 * 1024 * 1024)  # 11 MiB
        response = client.post("/api/corpus/login", data=huge_body)
        assert response.status_code == 413


class TestCorsOriginBuilder:
    def test_uses_frontend_url(self):
        with mock.patch.dict(os.environ, {"FRONTEND_URL": "https://app.example.com", "CORS_ORIGINS": ""}):
            origins = _build_cors_origins()
            assert "https://app.example.com" in origins

    def test_merges_cors_origins_and_frontend_url(self):
        env = {"FRONTEND_URL": "https://app.example.com", "CORS_ORIGINS": "https://other.example.com"}
        with mock.patch.dict(os.environ, env):
            origins = _build_cors_origins()
            assert "https://app.example.com" in origins
            assert "https://other.example.com" in origins

    def test_no_duplicates(self):
        env = {"FRONTEND_URL": "https://app.example.com", "CORS_ORIGINS": "https://app.example.com"}
        with mock.patch.dict(os.environ, env):
            origins = _build_cors_origins()
            assert origins.count("https://app.example.com") == 1

    def test_defaults_to_localhost(self):
        with mock.patch.dict(os.environ, {"FRONTEND_URL": "", "CORS_ORIGINS": ""}, clear=False):
            origins = _build_cors_origins()
            assert "http://localhost:5173" in origins


class TestDatabaseUrlResolution:
    def test_resolve_database_url_raises_when_missing(self):
        with mock.patch.dict(os.environ, {"DATABASE_URL": ""}, clear=False):
            with pytest.raises(RuntimeError, match="DATABASE_URL is not set"):
                resolve_database_url()

    def test_resolve_database_url_returns_url(self):
        with mock.patch.dict(os.environ, {"DATABASE_URL": "postgresql://u:p@localhost/db"}, clear=False):
            assert resolve_database_url() == "postgresql://u:p@localhost/db"


class TestUnhandledException:
    async def test_unhandled_exception_returns_json_without_leaking_trace(self, client):
        from app.main import unhandled_exception_handler  # pyrefly: ignore [missing-import]

        request = mock.Mock(method="GET", url=mock.Mock(path="/api/test"))
        response = await unhandled_exception_handler(request, ValueError("unexpected failure"))
        assert response.status_code == 500
        assert "Internal server error" in response.body.decode()
        assert "unexpected failure" in response.body.decode()
