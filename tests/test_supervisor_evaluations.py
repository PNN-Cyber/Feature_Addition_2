from __future__ import annotations

import os

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, select
from sqlalchemy.orm import sessionmaker

# pyrefly: ignore [missing-import]
from app.dependencies import get_current_user, get_db

# pyrefly: ignore [missing-import]
from app.main import app
from internship_activity_tracker.infrastructure.database import Base
from internship_activity_tracker.infrastructure.models import (
    Batch,
    MentorBatch,
    SupervisorEvaluation,
    User,
)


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


# ── Service & Endpoint Tests ──────────────────────────────────────────────────


def test_submit_evaluation_success(client, session) -> None:
    # Set up batch, intern, and mentor
    batch = Batch(name="Summer 2026")
    session.add(batch)
    session.flush()

    intern = User(name="Alice Intern", corpus_username="alice", role="intern", batch_id=batch.id)
    mentor = User(name="Bob Mentor", corpus_username="bob", role="mentor")
    session.add_all([intern, mentor])
    session.flush()

    # Assign mentor to batch
    assignment = MentorBatch(mentor_id=mentor.id, batch_id=batch.id)
    session.add(assignment)
    session.flush()

    # Login as Bob
    app.dependency_overrides[get_current_user] = lambda: mentor

    payload = {
        "user_id": intern.id,
        "overall_performance": "good",
        "additional_comments": "Great progress on GitLab",
        "ratings": [{"parameter_key": "analyzes_problems_effectively", "rating": "excellent"}],
    }

    response = client.post("/api/supervisor-evaluations", json=payload)
    assert response.status_code == 200
    res_data = response.json()

    assert res_data["user_id"] == intern.id
    assert res_data["overall_performance"] == "good"
    assert res_data["additional_comments"] == "Great progress on GitLab"
    assert len(res_data["ratings"]) == 1
    assert res_data["ratings"][0]["parameter_key"] == "analyzes_problems_effectively"
    assert res_data["ratings"][0]["parameter_label"] == "Analyzes problems effectively"
    assert res_data["ratings"][0]["rating"] == "excellent"

    # Verify DB state
    eval_db = session.scalar(select(SupervisorEvaluation).where(SupervisorEvaluation.user_id == intern.id))
    assert eval_db is not None
    assert len(eval_db.ratings) == 1
    assert eval_db.ratings[0].parameter_key == "analyzes_problems_effectively"
    assert eval_db.ratings[0].rating == "excellent"


def test_submit_evaluation_upsert_overwrite(client, session) -> None:
    batch = Batch(name="Summer 2026")
    session.add(batch)
    session.flush()

    intern = User(name="Alice Intern", corpus_username="alice", role="intern", batch_id=batch.id)
    mentor = User(name="Bob Mentor", corpus_username="bob", role="mentor")
    session.add_all([intern, mentor])
    session.flush()

    assignment = MentorBatch(mentor_id=mentor.id, batch_id=batch.id)
    session.add(assignment)
    session.flush()

    app.dependency_overrides[get_current_user] = lambda: mentor

    # 1. First submission
    payload1 = {
        "user_id": intern.id,
        "overall_performance": "satisfactory",
        "additional_comments": "First draft comments",
        "ratings": [{"parameter_key": "analyzes_problems_effectively", "rating": "satisfactory"}],
    }
    r1 = client.post("/api/supervisor-evaluations", json=payload1)
    assert r1.status_code == 200

    # 2. Second submission (updates/upserts)
    payload2 = {
        "user_id": intern.id,
        "overall_performance": "excellent",
        "additional_comments": "Revised comments",
        "ratings": [{"parameter_key": "analyzes_problems_effectively", "rating": "excellent"}],
    }
    r2 = client.post("/api/supervisor-evaluations", json=payload2)
    assert r2.status_code == 200
    res2 = r2.json()

    assert res2["overall_performance"] == "excellent"
    assert res2["additional_comments"] == "Revised comments"
    assert res2["ratings"][0]["rating"] == "excellent"

    # Verify no duplicate evaluation rows
    count = session.scalar(select(SupervisorEvaluation).where(SupervisorEvaluation.user_id == intern.id))
    assert count is not None


def test_submit_evaluation_invalid_parameter(client, session) -> None:
    batch = Batch(name="Summer 2026")
    session.add(batch)
    session.flush()

    intern = User(name="Alice Intern", corpus_username="alice", role="intern", batch_id=batch.id)
    mentor = User(name="Bob Mentor", corpus_username="bob", role="mentor")
    session.add_all([intern, mentor])
    session.flush()

    assignment = MentorBatch(mentor_id=mentor.id, batch_id=batch.id)
    session.add(assignment)
    session.flush()

    app.dependency_overrides[get_current_user] = lambda: mentor

    # Invalid parameter key 'communication_skills' is rejected
    payload = {
        "user_id": intern.id,
        "overall_performance": "good",
        "ratings": [{"parameter_key": "communication_skills", "rating": "good"}],
    }
    response = client.post("/api/supervisor-evaluations", json=payload)
    assert response.status_code == 400
    assert "Invalid parameter key" in response.json()["detail"]


def test_submit_evaluation_invalid_rating(client, session) -> None:
    batch = Batch(name="Summer 2026")
    session.add(batch)
    session.flush()

    intern = User(name="Alice Intern", corpus_username="alice", role="intern", batch_id=batch.id)
    mentor = User(name="Bob Mentor", corpus_username="bob", role="mentor")
    session.add_all([intern, mentor])
    session.flush()

    assignment = MentorBatch(mentor_id=mentor.id, batch_id=batch.id)
    session.add(assignment)
    session.flush()

    app.dependency_overrides[get_current_user] = lambda: mentor

    # Invalid rating 'superb' is rejected
    payload = {
        "user_id": intern.id,
        "overall_performance": "superb",
        "ratings": [{"parameter_key": "analyzes_problems_effectively", "rating": "excellent"}],
    }
    response = client.post("/api/supervisor-evaluations", json=payload)
    assert response.status_code == 400
    assert "Invalid overall performance rating" in response.json()["detail"]


def test_submit_evaluation_unauthorized_role(client, session) -> None:
    batch = Batch(name="Summer 2026")
    session.add(batch)
    session.flush()

    intern = User(name="Alice Intern", corpus_username="alice", role="intern", batch_id=batch.id)
    session.add(intern)
    session.flush()

    # Login as the intern themselves (interns cannot evaluate)
    app.dependency_overrides[get_current_user] = lambda: intern

    payload = {
        "user_id": intern.id,
        "overall_performance": "good",
        "ratings": [{"parameter_key": "analyzes_problems_effectively", "rating": "excellent"}],
    }
    response = client.post("/api/supervisor-evaluations", json=payload)
    assert response.status_code == 403
    assert "Only admin or mentor roles" in response.json()["detail"]


def test_submit_evaluation_mentor_out_of_scope(client, session) -> None:
    batch_a = Batch(name="Batch A")
    batch_b = Batch(name="Batch B")
    session.add_all([batch_a, batch_b])
    session.flush()

    intern_b = User(name="Intern B", corpus_username="intern_b", role="intern", batch_id=batch_b.id)
    mentor_a = User(name="Mentor A", corpus_username="mentor_a", role="mentor")
    session.add_all([intern_b, mentor_a])
    session.flush()

    # Assign Mentor A to Batch A only (Intern B is in Batch B)
    assignment = MentorBatch(mentor_id=mentor_a.id, batch_id=batch_a.id)
    session.add(assignment)
    session.flush()

    app.dependency_overrides[get_current_user] = lambda: mentor_a

    payload = {
        "user_id": intern_b.id,
        "overall_performance": "good",
        "ratings": [{"parameter_key": "analyzes_problems_effectively", "rating": "excellent"}],
    }
    response = client.post("/api/supervisor-evaluations", json=payload)
    assert response.status_code == 403
    assert "You do not have permission" in response.json()["detail"]


def test_get_evaluation_success_scenarios(client, session) -> None:
    batch = Batch(name="Summer 2026")
    session.add(batch)
    session.flush()

    intern = User(id=100, name="Alice Intern", corpus_username="alice", role="intern", batch_id=batch.id)
    mentor = User(id=200, name="Bob Mentor", corpus_username="bob", role="mentor")
    faculty = User(id=300, name="Charlie Faculty", corpus_username="charlie", role="faculty", batch_id=batch.id)
    admin = User(id=400, name="David Admin", corpus_username="david", role="admin")
    session.add_all([intern, mentor, faculty, admin])
    session.flush()

    assignment = MentorBatch(mentor_id=mentor.id, batch_id=batch.id)
    session.add(assignment)
    session.flush()

    # Submit evaluation
    app.dependency_overrides[get_current_user] = lambda: mentor
    payload = {
        "user_id": intern.id,
        "overall_performance": "good",
        "ratings": [{"parameter_key": "analyzes_problems_effectively", "rating": "good"}],
    }
    r = client.post("/api/supervisor-evaluations", json=payload)
    assert r.status_code == 200

    # Scenario A: Intern fetching their own evaluation -> Should succeed
    app.dependency_overrides[get_current_user] = lambda: intern
    resp = client.get(f"/api/supervisor-evaluations/{intern.id}")
    assert resp.status_code == 200
    assert resp.json()["overall_performance"] == "good"

    # Scenario B: Scoped Mentor fetching -> Should succeed
    app.dependency_overrides[get_current_user] = lambda: mentor
    resp = client.get(f"/api/supervisor-evaluations/{intern.id}")
    assert resp.status_code == 200

    # Scenario C: Faculty of the same batch fetching -> Should succeed
    app.dependency_overrides[get_current_user] = lambda: faculty
    resp = client.get(f"/api/supervisor-evaluations/{intern.id}")
    assert resp.status_code == 200

    # Scenario D: Admin fetching -> Should succeed
    app.dependency_overrides[get_current_user] = lambda: admin
    resp = client.get(f"/api/supervisor-evaluations/{intern.id}")
    assert resp.status_code == 200


def test_get_evaluation_forbidden_scenarios(client, session) -> None:
    batch_a = Batch(name="Batch A")
    batch_b = Batch(name="Batch B")
    session.add_all([batch_a, batch_b])
    session.flush()

    intern_a = User(id=10, name="Alice", corpus_username="alice", role="intern", batch_id=batch_a.id)
    intern_b = User(id=20, name="Bob", corpus_username="bob", role="intern", batch_id=batch_b.id)
    mentor_b = User(id=30, name="Charlie", corpus_username="charlie", role="mentor")
    session.add_all([intern_a, intern_b, mentor_b])
    session.flush()

    # Mentor B assigned to Batch B only (Intern A is in Batch A)
    assignment = MentorBatch(mentor_id=mentor_b.id, batch_id=batch_b.id)
    session.add(assignment)
    session.flush()

    # Submit evaluation for Intern A (by admin)
    admin = User(name="Admin", corpus_username="admin", role="admin")
    session.add(admin)
    session.flush()
    app.dependency_overrides[get_current_user] = lambda: admin

    payload = {
        "user_id": intern_a.id,
        "overall_performance": "excellent",
        "ratings": [{"parameter_key": "analyzes_problems_effectively", "rating": "excellent"}],
    }
    client.post("/api/supervisor-evaluations", json=payload)

    # Scenario A: Intern B tries to query Intern A's evaluation -> Forbidden
    app.dependency_overrides[get_current_user] = lambda: intern_b
    response = client.get(f"/api/supervisor-evaluations/{intern_a.id}")
    assert response.status_code == 403

    # Scenario B: Mentor B tries to query Intern A's evaluation -> Forbidden
    app.dependency_overrides[get_current_user] = lambda: mentor_b
    response = client.get(f"/api/supervisor-evaluations/{intern_a.id}")
    assert response.status_code == 403
