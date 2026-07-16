"""HTTP-level tests for the hackathon CRUD router.

These cover the wiring the service tests cannot: that payloads bind, that
responses serialize, and that service errors map to the right status codes.
They require a running PostgreSQL instance (DATABASE_URL) and are skipped
automatically when it is unreachable (see conftest.py).
"""

from __future__ import annotations

import os
from datetime import datetime, timedelta

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

# pyrefly: ignore [missing-import]
from app.dependencies import get_current_user, get_db

# pyrefly: ignore [missing-import]
from app.main import app
from internship_activity_tracker.application import hackathon_service
from internship_activity_tracker.infrastructure.database import Base
from internship_activity_tracker.infrastructure.models import Batch, User

START_DT = datetime.now().replace(microsecond=0) + timedelta(days=30)
END_DT = START_DT + timedelta(days=10)
PHASE_DEADLINE = START_DT + timedelta(days=1)
START = START_DT.isoformat()
END = END_DT.isoformat()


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


class _RoleClient:
    def __init__(self, session, user: User):
        self._session = session
        self._user = user
        self._client = TestClient(app)

    def __getattr__(self, name):
        attribute = getattr(self._client, name)
        if name not in {"get", "post", "patch", "delete", "put"}:
            return attribute

        def request(*args, **kwargs):
            app.dependency_overrides[get_db] = lambda: self._session
            app.dependency_overrides[get_current_user] = lambda: self._user
            return attribute(*args, **kwargs)

        return request


def _client(session, role: str) -> _RoleClient:
    user = User(name=role.title(), corpus_username=role, role=role)
    session.add(user)
    session.flush()
    return _RoleClient(session, user)


def _make_batch(session, name: str = "Batch") -> Batch:
    batch = Batch(name=name)
    session.add(batch)
    session.flush()
    return batch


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
        json={"name": "Ideation", "order": 0, "submission_deadline": PHASE_DEADLINE.isoformat()},
    )

    assert resp.status_code == 201
    assert resp.json()["name"] == "Ideation"


def test_add_phase_outside_window_returns_409(admin_client):
    created = admin_client.post("/api/hackathons", json=_payload()).json()

    resp = admin_client.post(
        f"/api/hackathons/{created['id']}/phases",
        json={"name": "Ideation", "order": 0, "submission_deadline": (END_DT + timedelta(days=1)).isoformat()},
    )

    assert resp.status_code == 409


def test_patch_phase_updates_order(admin_client):
    created = admin_client.post("/api/hackathons", json=_payload()).json()
    phase = admin_client.post(
        f"/api/hackathons/{created['id']}/phases",
        json={"name": "Ideation", "order": 0, "submission_deadline": PHASE_DEADLINE.isoformat()},
    ).json()

    resp = admin_client.patch(f"/api/hackathons/{created['id']}/phases/{phase['id']}", json={"order": 5})

    assert resp.status_code == 200
    assert resp.json()["order"] == 5


def test_delete_phase_returns_204(admin_client):
    created = admin_client.post("/api/hackathons", json=_payload()).json()
    phase = admin_client.post(
        f"/api/hackathons/{created['id']}/phases",
        json={"name": "Ideation", "order": 0, "submission_deadline": PHASE_DEADLINE.isoformat()},
    ).json()

    resp = admin_client.delete(f"/api/hackathons/{created['id']}/phases/{phase['id']}")

    assert resp.status_code == 204


def test_phases_serialize_in_order(admin_client):
    created = admin_client.post("/api/hackathons", json=_payload()).json()
    for order, name in ((2, "Demo"), (0, "Ideation"), (1, "Build")):
        admin_client.post(
            f"/api/hackathons/{created['id']}/phases",
            json={"name": name, "order": order, "submission_deadline": PHASE_DEADLINE.isoformat()},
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
        json={"name": "Ideation", "order": 0, "submission_deadline": PHASE_DEADLINE.isoformat()},
    )

    resp = admin_client.get(f"/api/hackathons/{created['id']}")

    assert resp.status_code == 200
    assert len(resp.json()["phases"]) == 1


def test_get_hackathon_returns_404(admin_client):
    resp = admin_client.get("/api/hackathons/9999")

    assert resp.status_code == 404


# ── registrations ──


def test_register_for_hackathon(session, admin_client, intern_client):
    created = admin_client.post("/api/hackathons", json=_payload()).json()

    resp = intern_client.post(f"/api/hackathons/{created['id']}/register")

    assert resp.status_code == 201
    assert resp.json()["hackathon_id"] == created["id"]


def test_register_for_hackathon_forbidden_for_admin(session, admin_client):
    created = admin_client.post("/api/hackathons", json=_payload()).json()

    resp = admin_client.post(f"/api/hackathons/{created['id']}/register")

    assert resp.status_code == 403


def test_register_already_registered(session, admin_client, intern_client):
    created = admin_client.post("/api/hackathons", json=_payload()).json()
    intern_client.post(f"/api/hackathons/{created['id']}/register")

    resp = intern_client.post(f"/api/hackathons/{created['id']}/register")

    assert resp.status_code == 409


def test_unregister_from_hackathon(session, admin_client, intern_client):
    created = admin_client.post("/api/hackathons", json=_payload()).json()
    intern_client.post(f"/api/hackathons/{created['id']}/register")

    resp = intern_client.delete(f"/api/hackathons/{created['id']}/register")

    assert resp.status_code == 204


# ── submissions ──


def test_submit_work_returns_201(session, admin_client, intern_client):
    created = admin_client.post("/api/hackathons", json=_payload()).json()
    admin_client.patch(f"/api/hackathons/{created['id']}", json={"status": "active"})
    phase = admin_client.post(
        f"/api/hackathons/{created['id']}/phases",
        json={"name": "Ideation", "order": 0, "submission_deadline": PHASE_DEADLINE.isoformat()},
    ).json()
    intern_client.post(f"/api/hackathons/{created['id']}/register")

    resp = intern_client.post(
        f"/api/hackathons/{created['id']}/phases/{phase['id']}/submissions",
        json={"file_urls": ["https://example.com/submit.pdf"], "notes": "Done!"},
    )

    assert resp.status_code == 201
    assert resp.json()["file_urls"] == ["https://example.com/submit.pdf"]


def test_list_submissions_returns_list(session, admin_client, intern_client):
    created = admin_client.post("/api/hackathons", json=_payload()).json()
    admin_client.patch(f"/api/hackathons/{created['id']}", json={"status": "active"})
    phase = admin_client.post(
        f"/api/hackathons/{created['id']}/phases",
        json={"name": "Ideation", "order": 0, "submission_deadline": PHASE_DEADLINE.isoformat()},
    ).json()
    intern_client.post(f"/api/hackathons/{created['id']}/register")
    intern_client.post(
        f"/api/hackathons/{created['id']}/phases/{phase['id']}/submissions",
        json={"notes": "My work"},
    )

    resp = admin_client.get(f"/api/hackathons/{created['id']}/phases/{phase['id']}/submissions")

    assert resp.status_code == 200
    assert len(resp.json()) == 1


def test_score_submission_returns_updated(session, admin_client, intern_client):
    created = admin_client.post("/api/hackathons", json=_payload()).json()
    admin_client.patch(f"/api/hackathons/{created['id']}", json={"status": "active"})
    phase = admin_client.post(
        f"/api/hackathons/{created['id']}/phases",
        json={"name": "Ideation", "order": 0, "submission_deadline": PHASE_DEADLINE.isoformat(), "max_score": 100.0},
    ).json()
    intern_client.post(f"/api/hackathons/{created['id']}/register")
    sub = intern_client.post(
        f"/api/hackathons/{created['id']}/phases/{phase['id']}/submissions",
        json={"notes": "My work"},
    ).json()

    resp = admin_client.patch(
        f"/api/hackathons/{created['id']}/phases/{phase['id']}/submissions/{sub['id']}/score",
        json={"score": 85.0},
    )

    assert resp.status_code == 200
    assert resp.json()["score"] == 85.0


def test_leaderboard_returns_ranked(session, admin_client, intern_client):
    created = admin_client.post("/api/hackathons", json=_payload()).json()
    admin_client.patch(f"/api/hackathons/{created['id']}", json={"status": "active"})
    phase = admin_client.post(
        f"/api/hackathons/{created['id']}/phases",
        json={"name": "Ideation", "order": 0, "submission_deadline": PHASE_DEADLINE.isoformat(), "max_score": 100.0},
    ).json()
    intern_client.post(f"/api/hackathons/{created['id']}/register")
    sub = intern_client.post(
        f"/api/hackathons/{created['id']}/phases/{phase['id']}/submissions",
        json={"notes": "My work"},
    ).json()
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
    batch = _make_batch(session)
    admin_client.post("/api/hackathons", json=_payload())
    admin_client.post("/api/hackathons", json=_payload(name="Batched", batch_id=batch.id))

    resp = admin_client.get(f"/api/hackathons?batch_id={batch.id}")

    assert resp.status_code == 200
    assert resp.json()["total"] == 1


def test_create_hackathon_with_batch_id(session, admin_client):
    batch = _make_batch(session)
    resp = admin_client.post("/api/hackathons", json=_payload(batch_id=batch.id))

    assert resp.status_code == 201
    assert resp.json()["batch_id"] == batch.id
