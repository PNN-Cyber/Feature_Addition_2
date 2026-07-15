from __future__ import annotations

import pytest
from fastapi import status
from fastapi.testclient import TestClient

from app.dependencies import get_current_user, get_db  # pyrefly: ignore [missing-import]
from app.main import app  # pyrefly: ignore [missing-import]
from internship_activity_tracker.application.qr_service import generate_intern_qr_code, get_intern_qr_payload
from internship_activity_tracker.infrastructure.models import Batch, MentorBatch, User

pytestmark = pytest.mark.usefixtures("session")


@pytest.fixture(autouse=True)
def cleanup_overrides():
    yield
    app.dependency_overrides.clear()


def test_get_intern_qr_payload() -> None:
    user = User(corpus_username="alice123")
    assert get_intern_qr_payload(user) == "alice123"

    user_no_username = User(corpus_username=None)
    with pytest.raises(ValueError, match="valid corpus_username"):
        get_intern_qr_payload(user_no_username)


def test_qr_generation_determinism() -> None:
    user = User(corpus_username="alice123")
    qr1 = generate_intern_qr_code(user)
    qr2 = generate_intern_qr_code(user)
    assert qr1 == qr2
    assert len(qr1) > 0

    user2 = User(corpus_username="bob456")
    qr3 = generate_intern_qr_code(user2)
    assert qr1 != qr3


def test_self_service_qr_code(session) -> None:
    actor = User(name="Alice", corpus_username="alice123", role="intern")
    session.add(actor)
    session.flush()

    app.dependency_overrides[get_current_user] = lambda: actor
    app.dependency_overrides[get_db] = lambda: session

    client = TestClient(app)
    response = client.get("/api/me/qr-code")
    assert response.status_code == status.HTTP_200_OK
    assert response.headers["content-type"] == "image/svg+xml"
    assert len(response.content) > 0


def test_admin_can_retrieve_any_qr(session) -> None:
    admin_user = User(name="Admin", corpus_username="admin123", role="admin")
    intern_user = User(name="Intern", corpus_username="intern123", role="intern")
    session.add_all([admin_user, intern_user])
    session.flush()

    app.dependency_overrides[get_current_user] = lambda: admin_user
    app.dependency_overrides[get_db] = lambda: session

    client = TestClient(app)
    response = client.get(f"/api/users/{intern_user.id}/qr-code")
    assert response.status_code == status.HTTP_200_OK
    assert response.headers["content-type"] == "image/svg+xml"


def test_mentor_can_retrieve_in_scope_intern_qr(session) -> None:
    batch = Batch(name="Batch 1", start_date="2026-01-01", end_date="2026-12-31")
    session.add(batch)
    session.flush()

    mentor_user = User(name="Mentor", corpus_username="mentor123", role="mentor")
    session.add(mentor_user)
    session.flush()

    mentor_batch = MentorBatch(mentor_id=mentor_user.id, batch_id=batch.id)
    session.add(mentor_batch)

    intern_user = User(name="Intern", corpus_username="intern123", role="intern", batch_id=batch.id)
    session.add(intern_user)
    session.flush()

    session.refresh(mentor_user)

    app.dependency_overrides[get_current_user] = lambda: mentor_user
    app.dependency_overrides[get_db] = lambda: session

    client = TestClient(app)
    response = client.get(f"/api/users/{intern_user.id}/qr-code")
    assert response.status_code == status.HTTP_200_OK
    assert response.headers["content-type"] == "image/svg+xml"


def test_mentor_cannot_retrieve_out_of_scope_intern_qr(session) -> None:
    batch1 = Batch(name="Batch 1", start_date="2026-01-01", end_date="2026-12-31")
    batch2 = Batch(name="Batch 2", start_date="2026-01-01", end_date="2026-12-31")
    session.add_all([batch1, batch2])
    session.flush()

    mentor_user = User(name="Mentor", corpus_username="mentor123", role="mentor")
    session.add(mentor_user)
    session.flush()

    mentor_batch = MentorBatch(mentor_id=mentor_user.id, batch_id=batch1.id)
    session.add(mentor_batch)

    intern_user = User(name="Intern", corpus_username="intern123", role="intern", batch_id=batch2.id)
    session.add(intern_user)
    session.flush()

    session.refresh(mentor_user)

    app.dependency_overrides[get_current_user] = lambda: mentor_user
    app.dependency_overrides[get_db] = lambda: session

    client = TestClient(app)
    response = client.get(f"/api/users/{intern_user.id}/qr-code")
    assert response.status_code == status.HTTP_403_FORBIDDEN


def test_intern_cannot_retrieve_others_qr(session) -> None:
    intern1 = User(name="Intern 1", corpus_username="intern1", role="intern")
    intern2 = User(name="Intern 2", corpus_username="intern2", role="intern")
    session.add_all([intern1, intern2])
    session.flush()

    app.dependency_overrides[get_current_user] = lambda: intern1
    app.dependency_overrides[get_db] = lambda: session

    client = TestClient(app)
    response = client.get(f"/api/users/{intern2.id}/qr-code")
    assert response.status_code == status.HTTP_403_FORBIDDEN


def test_get_nonexistent_user_qr(session) -> None:
    admin_user = User(name="Admin", corpus_username="admin123", role="admin")
    session.add(admin_user)
    session.flush()

    app.dependency_overrides[get_current_user] = lambda: admin_user
    app.dependency_overrides[get_db] = lambda: session

    client = TestClient(app)
    response = client.get("/api/users/99999/qr-code")
    assert response.status_code == status.HTTP_404_NOT_FOUND
