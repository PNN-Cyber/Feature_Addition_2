from __future__ import annotations

import os
from unittest.mock import MagicMock, patch

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, select
from sqlalchemy.orm import sessionmaker

# pyrefly: ignore [missing-import]
from app.dependencies import get_corpus_token, get_current_user, get_db

# pyrefly: ignore [missing-import]
from app.main import app
from internship_activity_tracker.application import document_service
from internship_activity_tracker.application.exceptions import AppError
from internship_activity_tracker.infrastructure.database import Base
from internship_activity_tracker.infrastructure.models import Batch, GeneratedDocument, Team, User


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
def client(session):
    app.dependency_overrides[get_db] = lambda: session
    test_client = TestClient(app)
    yield test_client
    app.dependency_overrides.clear()


# ── Service Logic Tests ───────────────────────────────────────────────────────


@patch("internship_activity_tracker.application.document_service.upload_pdf_to_corpus")
@patch("internship_activity_tracker.application.document_service.render_html_to_pdf")
def test_generate_synopsis_agreement_success(mock_render, mock_upload, session) -> None:
    mock_render.return_value = b"fake-pdf-bytes"
    mock_upload.return_value = "corpus-file-123"

    # Set up batch and intern
    batch = Batch(name="Summer 2026", start_date="2026-06-01", end_date="2026-08-31")
    session.add(batch)
    session.flush()

    team = Team(name="Alpha Team", batch_id=batch.id, start_date="2026-06-01")
    session.add(team)
    session.flush()

    intern = User(
        name="John Doe",
        corpus_username="johndoe",
        email="john@example.com",
        role="intern",
        batch_id=batch.id,
        team_id=team.id,
    )
    session.add(intern)
    session.flush()

    # Generate document
    code = document_service.generate_synopsis_agreement(
        session,
        corpus_token="fake-token",
        user_id=intern.id,
        programme_type="Full-Time",
        objectives=["Learn Python", "Build backend features"],
    )

    assert len(code) == 20
    mock_render.assert_called_once()
    mock_upload.assert_called_once_with(
        "fake-token", f"synopsis_agreement_{intern.id}_{code}.pdf", b"fake-pdf-bytes", intern.id
    )

    # Check database
    doc = session.scalar(select(GeneratedDocument).where(GeneratedDocument.verification_code == code))
    assert doc is not None
    assert doc.user_id == intern.id
    assert doc.batch_id == batch.id
    assert doc.document_type == "synopsis_agreement"
    assert doc.corpus_file_id == "corpus-file-123"
    assert doc.source_snapshot["intern_name"] == "John Doe"
    assert doc.source_snapshot["programme_type"] == "Full-Time"
    assert doc.source_snapshot["objectives"] == ["Learn Python", "Build backend features"]


def test_generate_synopsis_agreement_duplicate_conflict(session) -> None:
    intern = User(name="John Doe", corpus_username="johndoe", role="intern")
    session.add(intern)
    session.flush()

    # Create an existing document
    existing_doc = GeneratedDocument(
        user_id=intern.id,
        document_type="synopsis_agreement",
        verification_code="existingcode12345678",
        source_snapshot={},
        generated_at=document_service.datetime.now(),
    )
    session.add(existing_doc)
    session.flush()

    from internship_activity_tracker.application.exceptions import ConflictError

    with pytest.raises(ConflictError, match="already been generated"):
        document_service.generate_synopsis_agreement(session, corpus_token="fake", user_id=intern.id)


def test_generate_completion_certificate_blocked_by_default(session) -> None:
    intern = User(name="John Doe", corpus_username="johndoe", role="intern")
    session.add(intern)
    session.flush()

    # Certificate should fail by default because prerequisite checks return False
    with pytest.raises(AppError) as exc_info:
        document_service.generate_completion_certificate(session, corpus_token="fake", user_id=intern.id)
    assert exc_info.value.status_code == 400
    assert "Every week must have both faculty and mentor approval" in exc_info.value.message


@patch("internship_activity_tracker.application.document_service.upload_pdf_to_corpus")
@patch("internship_activity_tracker.application.document_service.render_html_to_pdf")
@patch("internship_activity_tracker.application.document_service.has_weekly_approvals")
@patch("internship_activity_tracker.application.document_service.has_submitted_feedback")
@patch("internship_activity_tracker.application.document_service.has_overall_approval")
@patch("internship_activity_tracker.application.document_service.get_overall_approval_grade")
def test_generate_completion_certificate_success_when_approved(
    mock_grade, mock_overall, mock_feedback, mock_weekly, mock_render, mock_upload, session
) -> None:
    mock_grade.return_value = "A"
    mock_overall.return_value = True
    mock_feedback.return_value = True
    mock_weekly.return_value = True
    mock_render.return_value = b"fake-cert-bytes"
    mock_upload.return_value = "cert-corpus-id"

    batch = Batch(name="Summer 2026")
    session.add(batch)
    session.flush()

    intern = User(name="John Doe", corpus_username="johndoe", role="intern", batch_id=batch.id)
    session.add(intern)
    session.flush()

    code = document_service.generate_completion_certificate(session, corpus_token="fake-token", user_id=intern.id)
    assert len(code) == 20

    doc = session.scalar(select(GeneratedDocument).where(GeneratedDocument.verification_code == code))
    assert doc is not None
    assert doc.document_type == "completion_certificate"
    assert doc.corpus_file_id == "cert-corpus-id"


@patch("internship_activity_tracker.application.document_service.upload_pdf_to_corpus")
@patch("internship_activity_tracker.application.document_service.render_html_to_pdf")
@patch("internship_activity_tracker.application.document_service.get_overall_approved_interns_for_batch")
def test_generate_batch_roster_success(mock_approved_interns, mock_render, mock_upload, session) -> None:
    mock_render.return_value = b"fake-roster-bytes"
    mock_upload.return_value = "roster-corpus-id"

    batch = Batch(name="Winter 2026")
    session.add(batch)
    session.flush()

    team = Team(name="Beta Team", batch_id=batch.id, start_date="2026-01-01")
    session.add(team)
    session.flush()

    intern = User(
        id=42,
        name="Alice Smith",
        corpus_username="alice",
        email="alice@example.com",
        role="intern",
        batch_id=batch.id,
        team_id=team.id,
    )
    session.add(intern)
    session.flush()

    # Mock the approved interns helper to return this intern
    mock_approved_interns.return_value = [intern]

    code = document_service.generate_batch_roster(session, corpus_token="fake-token", batch_id=batch.id)
    assert len(code) == 20

    doc = session.scalar(select(GeneratedDocument).where(GeneratedDocument.verification_code == code))
    assert doc is not None
    assert doc.document_type == "batch_roster"
    assert doc.batch_id == batch.id
    assert doc.user_id is None
    assert doc.source_snapshot["interns"][0]["name"] == "Alice Smith"


# ── Web API Layer & Role Scoping Tests ─────────────────────────────────────────


def test_rbac_intern_generation_restrictions(client, session) -> None:
    # Set up intern and another user
    intern1 = User(id=10, name="Alice", corpus_username="alice", role="intern")
    intern2 = User(id=20, name="Bob", corpus_username="bob", role="intern")
    session.add_all([intern1, intern2])
    session.flush()

    # Logged in as Alice
    app.dependency_overrides[get_current_user] = lambda: intern1
    app.dependency_overrides[get_corpus_token] = lambda: "alice-token"

    # Alice trying to generate Synopsis for herself -> Should call check_document_access which passes
    with (
        patch("app.routers.documents.document_service.generate_synopsis_agreement") as mock_gen,
        patch("app.routers.documents.check_document_access") as mock_check,
    ):
        mock_gen.return_value = "someverificationcode"
        # Mock database get
        doc = GeneratedDocument(
            verification_code="someverificationcode",
            document_type="synopsis_agreement",
            generated_at=document_service.datetime.now(),
            source_snapshot={},
        )
        session.add(doc)
        session.flush()

        response = client.post(
            "/api/documents/synopsis-agreement/generate",
            json={"user_id": 10, "programme_type": "Regular"},
        )
        assert response.status_code == 200
        mock_check.assert_called_once_with(session, intern1, 10)

    # Alice trying to generate Synopsis for Bob -> check_document_access should raise 403
    response = client.post(
        "/api/documents/synopsis-agreement/generate",
        json={"user_id": 20, "programme_type": "Regular"},
    )
    assert response.status_code == 403
    assert "do not have permission" in response.json()["detail"]


def test_rbac_mentor_and_admin_generation(client, session) -> None:
    batch = Batch(id=5, name="Batch A")
    session.add(batch)
    session.flush()

    intern = User(id=100, name="Alice", corpus_username="alice", role="intern", batch_id=5)
    mentor = User(id=200, name="Mentor Bob", corpus_username="bob", role="mentor")
    session.add_all([intern, mentor])
    session.flush()

    # Assign mentor to batch 5
    from internship_activity_tracker.infrastructure.models import MentorBatch

    assignment = MentorBatch(mentor_id=200, batch_id=5)
    session.add(assignment)
    session.flush()

    # Logged in as Mentor
    app.dependency_overrides[get_current_user] = lambda: mentor
    app.dependency_overrides[get_corpus_token] = lambda: "mentor-token"

    # Mentor generating for Alice (batch 5) -> Should pass because mentor is assigned to batch 5
    with patch("app.routers.documents.document_service.generate_synopsis_agreement") as mock_gen:
        mock_gen.return_value = "mentorcode1234567890"
        doc = GeneratedDocument(
            verification_code="mentorcode1234567890",
            document_type="synopsis_agreement",
            generated_at=document_service.datetime.now(),
            source_snapshot={},
        )
        session.add(doc)
        session.flush()

        response = client.post(
            "/api/documents/synopsis-agreement/generate",
            json={"user_id": 100, "programme_type": "Regular"},
        )
        assert response.status_code == 200


def test_download_document_rbac_and_corpus_proxy(client, session) -> None:
    intern = User(id=10, name="Alice", corpus_username="alice", role="intern")
    other_intern = User(id=20, name="Bob", corpus_username="bob", role="intern")
    session.add_all([intern, other_intern])
    session.flush()

    doc = GeneratedDocument(
        user_id=10,
        batch_id=None,
        document_type="synopsis_agreement",
        verification_code="abcdef12345678901234",
        source_snapshot={},
        corpus_file_id="corpus-uuid-1",
        generated_at=document_service.datetime.now(),
    )
    session.add(doc)
    session.flush()

    # 1. Logged in as Bob (other intern) trying to download Alice's document -> 403 Forbidden
    app.dependency_overrides[get_current_user] = lambda: other_intern
    app.dependency_overrides[get_corpus_token] = lambda: "bob-token"

    response = client.get("/api/documents/download/abcdef12345678901234")
    assert response.status_code == 403

    # 2. Logged in as Alice downloading her own document -> 200 OK (proxied)
    app.dependency_overrides[get_current_user] = lambda: intern
    app.dependency_overrides[get_corpus_token] = lambda: "alice-token"

    with (
        patch("app.routers.documents.CorpusClient") as MockClient,
        patch("app.routers.documents.requests.get") as mock_get,
    ):
        client_instance = MockClient.return_value
        client_instance.fetch_record_url.return_value = "https://corpus.swecha.org/file.pdf"

        mock_resp = MagicMock()
        mock_resp.content = b"pdf-data-stream"
        mock_resp.raise_for_status.return_value = None
        mock_get.return_value = mock_resp

        response = client.get("/api/documents/download/abcdef12345678901234")
        assert response.status_code == 200
        assert response.content == b"pdf-data-stream"
        assert response.headers["content-type"] == "application/pdf"
        client_instance.fetch_record_url.assert_called_once_with("corpus-uuid-1")
        mock_get.assert_called_once_with("https://corpus.swecha.org/file.pdf", timeout=15)
