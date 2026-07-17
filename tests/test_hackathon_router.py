"""HTTP-level tests for the hackathon CRUD router.

These cover the wiring the service tests cannot: that payloads bind, that
responses serialize, and that service errors map to the right status codes.
They require a running PostgreSQL instance (DATABASE_URL) and are skipped
automatically when it is unreachable (see conftest.py).
"""

from __future__ import annotations

import os
from datetime import datetime

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, select
from sqlalchemy.orm import sessionmaker

# pyrefly: ignore [missing-import]
from app.dependencies import get_current_user, get_db

# pyrefly: ignore [missing-import]
from app.main import app
from internship_activity_tracker.application import hackathon_service
from internship_activity_tracker.infrastructure.database import Base
from internship_activity_tracker.infrastructure.models import Batch, User

START = "2026-08-01T09:00:00"
END = "2026-08-10T18:00:00"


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


def _client(session, role: str) -> TestClient:
    user = User(name=role.title(), corpus_username=role, role=role)
    session.add(user)
    session.flush()
    app.dependency_overrides[get_db] = lambda: session
    app.dependency_overrides[get_current_user] = lambda: user
    return TestClient(app)


@pytest.fixture()
def admin_client(session):
    client = _client(session, "admin")
    yield client
    app.dependency_overrides.clear()


@pytest.fixture()
def intern_client(session):
    client = _client(session, "intern")
    yield client
    app.dependency_overrides.clear()


def _payload(**kw) -> dict:
    body = {"name": "Summer Hackathon", "start_date": START, "end_date": END, "max_team_size": 4}
    body.update(kw)
    return body


def test_create_hackathon_returns_201_and_draft(admin_client):
    resp = admin_client.post("/api/hackathons", json=_payload())

    assert resp.status_code == 201
    body = resp.json()
    assert body["name"] == "Summer Hackathon"
    assert body["status"] == "draft"
    assert body["phases"] == []


def test_create_hackathon_forbidden_for_intern(intern_client):
    resp = intern_client.post("/api/hackathons", json=_payload())

    assert resp.status_code == 403


def test_create_hackathon_inverted_window_returns_409(admin_client):
    resp = admin_client.post("/api/hackathons", json=_payload(start_date=END, end_date=START))

    assert resp.status_code == 409


def test_patch_hackathon_updates_name(admin_client):
    created = admin_client.post("/api/hackathons", json=_payload()).json()

    resp = admin_client.patch(f"/api/hackathons/{created['id']}", json={"name": "Renamed"})

    assert resp.status_code == 200
    assert resp.json()["name"] == "Renamed"


def test_patch_missing_hackathon_returns_404(admin_client):
    resp = admin_client.patch("/api/hackathons/9999", json={"name": "Nope"})

    assert resp.status_code == 404


def test_delete_hackathon_soft_deletes(admin_client):
    created = admin_client.post("/api/hackathons", json=_payload()).json()

    resp = admin_client.delete(f"/api/hackathons/{created['id']}")

    assert resp.status_code == 200
    assert resp.json()["status"] == "cancelled"


def test_delete_hackathon_forbidden_for_intern(session, intern_client):
    # Seeded through the service rather than a second client: dependency_overrides
    # is global, so two role-specific clients cannot be active in one test.
    author = User(name="Author", corpus_username="author", role="admin")
    session.add(author)
    session.flush()
    created = hackathon_service.create_hackathon(
        session,
        author,
        name="Summer Hackathon",
        description=None,
        start_date=datetime.fromisoformat(START),
        end_date=datetime.fromisoformat(END),
    )

    resp = intern_client.delete(f"/api/hackathons/{created['id']}")

    assert resp.status_code == 403


def test_add_phase_returns_201(admin_client):
    created = admin_client.post("/api/hackathons", json=_payload()).json()

    resp = admin_client.post(
        f"/api/hackathons/{created['id']}/phases",
        json={"name": "Ideation", "order": 0, "submission_deadline": "2026-08-02T12:00:00"},
    )

    assert resp.status_code == 201
    assert resp.json()["name"] == "Ideation"


def test_add_phase_outside_window_returns_409(admin_client):
    created = admin_client.post("/api/hackathons", json=_payload()).json()

    resp = admin_client.post(
        f"/api/hackathons/{created['id']}/phases",
        json={"name": "Ideation", "order": 0, "submission_deadline": "2026-09-01T12:00:00"},
    )

    assert resp.status_code == 409


def test_patch_phase_updates_order(admin_client):
    created = admin_client.post("/api/hackathons", json=_payload()).json()
    phase = admin_client.post(
        f"/api/hackathons/{created['id']}/phases",
        json={"name": "Ideation", "order": 0, "submission_deadline": "2026-08-02T12:00:00"},
    ).json()

    resp = admin_client.patch(f"/api/hackathons/{created['id']}/phases/{phase['id']}", json={"order": 5})

    assert resp.status_code == 200
    assert resp.json()["order"] == 5


def test_delete_phase_returns_204(admin_client):
    created = admin_client.post("/api/hackathons", json=_payload()).json()
    phase = admin_client.post(
        f"/api/hackathons/{created['id']}/phases",
        json={"name": "Ideation", "order": 0, "submission_deadline": "2026-08-02T12:00:00"},
    ).json()

    resp = admin_client.delete(f"/api/hackathons/{created['id']}/phases/{phase['id']}")

    assert resp.status_code == 204


def test_phases_serialize_in_order(admin_client):
    created = admin_client.post("/api/hackathons", json=_payload()).json()
    for order, name in ((2, "Demo"), (0, "Ideation"), (1, "Build")):
        admin_client.post(
            f"/api/hackathons/{created['id']}/phases",
            json={"name": name, "order": order, "submission_deadline": "2026-08-02T12:00:00"},
        )

    body = admin_client.patch(f"/api/hackathons/{created['id']}", json={"name": "Summer Hackathon"}).json()

    assert [p["name"] for p in body["phases"]] == ["Ideation", "Build", "Demo"]


def test_datetime_validation_returns_422(admin_client):
    resp = admin_client.post("/api/hackathons", json=_payload(start_date="not-a-date"))

    assert resp.status_code == 422


# ── list / get ──


def test_list_hackathons_returns_list(admin_client):
    admin_client.post("/api/hackathons", json=_payload())
    admin_client.post("/api/hackathons", json=_payload(name="Hack 2"))

    resp = admin_client.get("/api/hackathons")

    assert resp.status_code == 200
    body = resp.json()
    assert body["total"] == 2
    assert len(body["hackathons"]) == 2


def test_list_hackathons_filter_by_status(admin_client):
    created = admin_client.post("/api/hackathons", json=_payload()).json()
    admin_client.patch(f"/api/hackathons/{created['id']}", json={"status": "active"})

    resp = admin_client.get("/api/hackathons?status=active")

    assert resp.status_code == 200
    assert resp.json()["total"] == 1


def test_get_hackathon_returns_detail(admin_client):
    created = admin_client.post("/api/hackathons", json=_payload()).json()
    admin_client.post(
        f"/api/hackathons/{created['id']}/phases",
        json={"name": "Ideation", "order": 0, "submission_deadline": "2026-08-02T12:00:00"},
    )

    resp = admin_client.get(f"/api/hackathons/{created['id']}")

    assert resp.status_code == 200
    assert len(resp.json()["phases"]) == 1


def test_get_hackathon_returns_404(admin_client):
    resp = admin_client.get("/api/hackathons/9999")

    assert resp.status_code == 404


# ── registrations ──


def test_register_for_hackathon(session, admin_client):
    created = admin_client.post("/api/hackathons", json=_payload()).json()

    intern_user = User(name="Intern", corpus_username="intern", role="intern")
    session.add(intern_user)
    session.flush()
    app.dependency_overrides[get_current_user] = lambda: intern_user

    resp = admin_client.post(f"/api/hackathons/{created['id']}/register")

    assert resp.status_code == 201
    assert resp.json()["hackathon_id"] == created["id"]


def test_register_for_hackathon_forbidden_for_admin(session, admin_client):
    created = admin_client.post("/api/hackathons", json=_payload()).json()

    resp = admin_client.post(f"/api/hackathons/{created['id']}/register")

    assert resp.status_code == 403


def test_register_already_registered(session, admin_client):
    created = admin_client.post("/api/hackathons", json=_payload()).json()

    intern_user = User(name="Intern", corpus_username="intern", role="intern")
    session.add(intern_user)
    session.flush()
    app.dependency_overrides[get_current_user] = lambda: intern_user

    admin_client.post(f"/api/hackathons/{created['id']}/register")
    resp = admin_client.post(f"/api/hackathons/{created['id']}/register")

    assert resp.status_code == 409


def test_unregister_from_hackathon(session, admin_client):
    created = admin_client.post("/api/hackathons", json=_payload()).json()

    intern_user = User(name="Intern", corpus_username="intern", role="intern")
    session.add(intern_user)
    session.flush()
    app.dependency_overrides[get_current_user] = lambda: intern_user

    admin_client.post(f"/api/hackathons/{created['id']}/register")
    resp = admin_client.delete(f"/api/hackathons/{created['id']}/register")

    assert resp.status_code == 204


# ── submissions ──


def test_submit_work_returns_201(session, admin_client):
    created = admin_client.post("/api/hackathons", json=_payload()).json()
    admin_client.patch(f"/api/hackathons/{created['id']}", json={"status": "active"})
    phase = admin_client.post(
        f"/api/hackathons/{created['id']}/phases",
        json={"name": "Ideation", "order": 0, "submission_deadline": "2026-08-05T12:00:00"},
    ).json()

    intern_user = User(name="Intern", corpus_username="intern", role="intern")
    session.add(intern_user)
    session.flush()
    app.dependency_overrides[get_current_user] = lambda: intern_user

    admin_client.post(f"/api/hackathons/{created['id']}/register")
    resp = admin_client.post(
        f"/api/hackathons/{created['id']}/phases/{phase['id']}/submissions",
        json={"file_urls": ["https://example.com/submit.pdf"], "notes": "Done!"},
    )

    assert resp.status_code == 201
    assert resp.json()["file_urls"] == ["https://example.com/submit.pdf"]


def test_list_submissions_returns_list(session, admin_client):
    created = admin_client.post("/api/hackathons", json=_payload()).json()
    admin_client.patch(f"/api/hackathons/{created['id']}", json={"status": "active"})
    phase = admin_client.post(
        f"/api/hackathons/{created['id']}/phases",
        json={"name": "Ideation", "order": 0, "submission_deadline": "2026-08-05T12:00:00"},
    ).json()

    # switch to intern to register and submit
    intern_user = User(name="Intern", corpus_username="intern", role="intern")
    session.add(intern_user)
    session.flush()
    app.dependency_overrides[get_current_user] = lambda: intern_user

    admin_client.post(f"/api/hackathons/{created['id']}/register")
    admin_client.post(
        f"/api/hackathons/{created['id']}/phases/{phase['id']}/submissions",
        json={"notes": "My work"},
    )

    # switch back to admin to view submissions
    admin_user = session.scalar(select(User).where(User.role == "admin"))
    app.dependency_overrides[get_current_user] = lambda: admin_user

    resp = admin_client.get(f"/api/hackathons/{created['id']}/phases/{phase['id']}/submissions")

    assert resp.status_code == 200
    assert len(resp.json()) == 1


def test_score_submission_returns_updated(session, admin_client):
    created = admin_client.post("/api/hackathons", json=_payload()).json()
    admin_client.patch(f"/api/hackathons/{created['id']}", json={"status": "active"})
    phase = admin_client.post(
        f"/api/hackathons/{created['id']}/phases",
        json={"name": "Ideation", "order": 0, "submission_deadline": "2026-08-05T12:00:00", "max_score": 100.0},
    ).json()

    # switch to intern to register and submit
    intern_user = User(name="Intern", corpus_username="intern", role="intern")
    session.add(intern_user)
    session.flush()
    app.dependency_overrides[get_current_user] = lambda: intern_user

    admin_client.post(f"/api/hackathons/{created['id']}/register")
    sub = admin_client.post(
        f"/api/hackathons/{created['id']}/phases/{phase['id']}/submissions",
        json={"notes": "My work"},
    ).json()

    # switch back to admin to score
    admin_user = session.scalar(select(User).where(User.role == "admin"))
    app.dependency_overrides[get_current_user] = lambda: admin_user

    resp = admin_client.patch(
        f"/api/hackathons/{created['id']}/phases/{phase['id']}/submissions/{sub['id']}/score",
        json={"score": 85.0},
    )

    assert resp.status_code == 200
    assert resp.json()["score"] == 85.0


def test_leaderboard_returns_ranked(session, admin_client):
    created = admin_client.post("/api/hackathons", json=_payload()).json()
    admin_client.patch(f"/api/hackathons/{created['id']}", json={"status": "active"})
    phase = admin_client.post(
        f"/api/hackathons/{created['id']}/phases",
        json={"name": "Ideation", "order": 0, "submission_deadline": "2026-08-05T12:00:00", "max_score": 100.0},
    ).json()

    # switch to intern to register and submit
    intern_user = User(name="Intern", corpus_username="intern", role="intern")
    session.add(intern_user)
    session.flush()
    app.dependency_overrides[get_current_user] = lambda: intern_user

    admin_client.post(f"/api/hackathons/{created['id']}/register")
    sub = admin_client.post(
        f"/api/hackathons/{created['id']}/phases/{phase['id']}/submissions",
        json={"notes": "My work"},
    ).json()

    # switch back to admin to score and view leaderboard
    admin_user = session.scalar(select(User).where(User.role == "admin"))
    app.dependency_overrides[get_current_user] = lambda: admin_user

    admin_client.patch(
        f"/api/hackathons/{created['id']}/phases/{phase['id']}/submissions/{sub['id']}/score",
        json={"score": 95.0},
    )

    resp = admin_client.get(f"/api/hackathons/{created['id']}/leaderboard")

    assert resp.status_code == 200
    assert len(resp.json()["entries"]) == 1
    assert resp.json()["entries"][0]["total_score"] == 95.0


# ── #139: listing/detail features ──


def test_list_hackathons_paginated(session, admin_client):
    for i in range(5):
        admin_client.post("/api/hackathons", json=_payload(name=f"Hack {i}"))

    resp = admin_client.get("/api/hackathons?page=1&per_page=2")

    assert resp.status_code == 200
    body = resp.json()
    assert body["total"] == 5
    assert len(body["hackathons"]) == 2
    assert body["page"] == 1
    assert body["per_page"] == 2
    assert body["total_pages"] == 3


def test_list_hackathons_filter_by_batch_id(session, admin_client):
    batch = Batch(id=1, name="Batch 1")
    session.add(batch)
    session.flush()
    admin_client.post("/api/hackathons", json=_payload())
    admin_client.post("/api/hackathons", json=_payload(name="Batched", batch_id=1))

    resp = admin_client.get("/api/hackathons?batch_id=1")

    assert resp.status_code == 200
    assert resp.json()["total"] == 1


def test_create_hackathon_with_batch_id(session, admin_client):
    batch = Batch(id=3, name="Batch 3")
    session.add(batch)
    session.flush()
    resp = admin_client.post("/api/hackathons", json=_payload(batch_id=3))

    assert resp.status_code == 201
    assert resp.json()["batch_id"] == 3
