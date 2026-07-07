"""Tests for QR code generation endpoints."""

from __future__ import annotations

from io import BytesIO
from unittest.mock import MagicMock, patch

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

from app.dependencies import get_current_user, get_db  # pyrefly: ignore [missing-import]
from app.main import app  # pyrefly: ignore [missing-import]
from app.routers import qr as qr_router  # pyrefly: ignore [missing-import]
from internship_activity_tracker.infrastructure.database import Base
from internship_activity_tracker.infrastructure.models import User


# In-memory SQLite database for testing
TEST_DATABASE_URL = "sqlite:///:memory:?check_same_thread=false"


@pytest.fixture()
def db_session():
    engine = create_engine(TEST_DATABASE_URL, connect_args={"check_same_thread": False})
    Base.metadata.create_all(engine)
    factory = sessionmaker(bind=engine, expire_on_commit=False, autoflush=False)
    session = factory()
    try:
        yield session
    finally:
        session.close()
        Base.metadata.drop_all(engine)
        engine.dispose()


def test_generate_qr_code_deterministic():
    """QR code generation is deterministic for the same input."""
    from app.routers.qr import _generate_qr_code

    buffer1 = _generate_qr_code("intern:42")
    buffer2 = _generate_qr_code("intern:42")

    # Both should produce identical bytes
    assert buffer1.getvalue() == buffer2.getvalue()


def test_get_qr_code_endpoint_format():
    """The QR code endpoint uses the expected stable identifier format."""
    from app.routers.qr import _get_qr_code_endpoint

    user = User(id=123, name="Test", corpus_username="test", role="intern")
    assert _get_qr_code_endpoint(user) == "intern:123"


def test_my_qr_code_returns_png():
    """GET /api/me/qr returns a PNG image for the current user."""
    client = TestClient(app)

    # Mock the current user
    mock_user = User(id=1, name="Alice", corpus_username="alice", role="intern")

    app.dependency_overrides[get_current_user] = lambda: mock_user

    try:
        response = client.get("/api/me/qr")
        assert response.status_code == 200
        assert response.headers["content-type"] == "image/png"
        # PNG magic bytes
        assert response.content.startswith(b"\x89PNG\r\n\x1a\n")
    finally:
        app.dependency_overrides.pop(get_current_user, None)


def test_user_qr_code_mentor_access(db_session):
    """GET /api/users/{user_id}/qr returns QR for mentor/admin."""
    client = TestClient(app)

    # Setup: create admin and intern
    admin = User(name="Admin", corpus_username="admin", role="admin")
    intern = User(name="Intern", corpus_username="intern1", role="intern")
    db_session.add_all([admin, intern])
    db_session.flush()

    # Create a mock admin user with mentor_batches relationship
    mock_admin = User(id=admin.id, name="Admin", corpus_username="admin", role="admin")

    app.dependency_overrides[get_current_user] = lambda: mock_admin
    app.dependency_overrides[get_db] = lambda: db_session

    try:
        response = client.get(f"/api/users/{intern.id}/qr")
        assert response.status_code == 200
        assert response.headers["content-type"] == "image/png"
        assert response.content.startswith(b"\x89PNG\r\n\x1a\n")
    finally:
        app.dependency_overrides.pop(get_current_user, None)
        app.dependency_overrides.pop(get_db, None)


def test_user_qr_code_intern_forbidden(db_session):
    """Interns cannot access another user's QR code."""
    client = TestClient(app)

    # Setup: create two interns
    intern1 = User(name="Intern1", corpus_username="intern1", role="intern")
    intern2 = User(name="Intern2", corpus_username="intern2", role="intern")
    db_session.add_all([intern1, intern2])
    db_session.flush()

    app.dependency_overrides[get_current_user] = lambda: intern1
    app.dependency_overrides[get_db] = lambda: db_session

    try:
        response = client.get(f"/api/users/{intern2.id}/qr")
        assert response.status_code == 403
    finally:
        app.dependency_overrides.pop(get_current_user, None)
        app.dependency_overrides.pop(get_db, None)


def test_user_record_includes_qr_code_url():
    """UserRecord response includes qr_code_url field."""
    from app.schemas.roster import UserRecord

    data = {
        "id": 42,
        "name": "Test",
        "corpus_username": "test",
        "email": "",
        "institution_id": "",
        "institution_name": "",
        "gitlab_username": "",
        "global_username": "",
        "global_email": "",
        "date_of_joining": "",
        "role": "intern",
        "team_id": None,
        "team_name": "",
        "batch_id": None,
        "batch_name": "",
        "mentor_batch_ids": [],
        "qr_code_url": "/api/users/42/qr",
    }

    record = UserRecord(**data)
    assert record.qr_code_url == "/api/users/42/qr"


def test_qr_code_content_corresponds_to_user_id(db_session):
    """The QR code encodes the correct user ID."""
    from app.routers.qr import _generate_qr_code, _get_qr_code_endpoint

    user = User(id=999, name="QR Test", corpus_username="qrtest", role="intern")

    encoded = _get_qr_code_endpoint(user)
    assert encoded == "intern:999"

    buffer = _generate_qr_code(encoded)
    # Verify it's valid PNG and non-empty
    assert len(buffer.getvalue()) > 50
    assert buffer.getvalue().startswith(b"\x89PNG\r\n\x1a\n")