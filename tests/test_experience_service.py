import os
from datetime import date

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

from app.dependencies import get_current_user, get_db
from app.main import app
from internship_activity_tracker.application.exceptions import ForbiddenError, NotFoundError
from internship_activity_tracker.application.experience_service import (
    create_experience,
    delete_experience,
    list_my_experiences,
    list_user_experiences,
    update_experience,
)
from internship_activity_tracker.infrastructure.database import Base
from internship_activity_tracker.infrastructure.models import Batch, Experience, MentorBatch, User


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
def intern(session):
    user = User(name="Intern", corpus_username="intern", role="intern")
    session.add(user)
    session.flush()
    return user


@pytest.fixture()
def api_client(session, intern):
    def override_db():
        yield session

    app.dependency_overrides[get_db] = override_db
    app.dependency_overrides[get_current_user] = lambda: intern
    client = TestClient(app)
    try:
        yield client
    finally:
        app.dependency_overrides.clear()


def test_create_and_list_experience_ordered_by_start_date_desc(session, intern):
    create_experience(
        session,
        intern,
        {"title": "First", "organization": "Org A", "start_date": date(2025, 1, 1)},
    )
    create_experience(
        session,
        intern,
        {"title": "Second", "organization": "Org B", "start_date": date(2026, 1, 1)},
    )

    rows = list_my_experiences(session, intern)

    assert [row["title"] for row in rows] == ["Second", "First"]


def test_update_and_delete_requires_owner(session, intern):
    other = User(name="Other", corpus_username="other", role="intern")
    session.add(other)
    session.flush()
    row = create_experience(session, intern, {"title": "Owner Only", "organization": "Org"})

    with pytest.raises(ForbiddenError):
        update_experience(session, other, row["id"], {"title": "Changed"})
    with pytest.raises(ForbiddenError):
        delete_experience(session, other, row["id"])

    updated = update_experience(session, intern, row["id"], {"title": "Updated"})
    assert updated["title"] == "Updated"
    delete_experience(session, intern, row["id"])

    with pytest.raises(NotFoundError):
        update_experience(session, intern, row["id"], {"title": "Gone"})


def test_mentor_can_read_assigned_batch_experience(session, intern):
    batch = Batch(name="Batch A")
    mentor = User(name="Mentor", corpus_username="mentor", role="mentor")
    session.add_all([batch, mentor])
    session.flush()
    intern.batch_id = batch.id
    session.add(MentorBatch(mentor_id=mentor.id, batch_id=batch.id))
    create_experience(session, intern, {"title": "Visible", "organization": "Org"})

    rows = list_user_experiences(session, mentor, intern.id)

    assert rows[0]["title"] == "Visible"


def test_mentor_cannot_read_unassigned_batch_experience(session, intern):
    mentor = User(name="Mentor", corpus_username="mentor", role="mentor")
    session.add(mentor)
    session.flush()

    with pytest.raises(ForbiddenError):
        list_user_experiences(session, mentor, intern.id)


def test_user_delete_cascades_experience(session, intern):
    create_experience(session, intern, {"title": "Temporary", "organization": "Org"})
    session.delete(intern)
    session.flush()

    assert session.query(Experience).count() == 0


def test_profile_experience_endpoints_crud(api_client):
    created = api_client.post(
        "/api/profile/experience",
        json={
            "title": "Software Engineering Intern",
            "organization": "Swecha",
            "employment_type": "Internship",
            "location": "Hyderabad",
            "start_date": "2026-01-01",
            "end_date": "2026-06-30",
            "description": "Built backend APIs.",
        },
    )
    assert created.status_code == 200
    experience_id = created.json()["id"]

    listed = api_client.get("/api/profile/experience")
    assert listed.status_code == 200
    assert listed.json()["experiences"][0]["title"] == "Software Engineering Intern"

    updated = api_client.put(
        f"/api/profile/experience/{experience_id}",
        json={"title": "Backend Intern", "organization": "Swecha"},
    )
    assert updated.status_code == 200
    assert updated.json()["title"] == "Backend Intern"

    deleted = api_client.delete(f"/api/profile/experience/{experience_id}")
    assert deleted.status_code == 200
    assert deleted.json() == {"status": "ok"}
    assert api_client.get("/api/profile/experience").json()["experiences"] == []
