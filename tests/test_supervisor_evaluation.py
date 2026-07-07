import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

# pyrefly: ignore [missing-import]
from app.dependencies import get_current_user, get_db

# pyrefly: ignore [missing-import]
from app.main import app
from internship_activity_tracker.application.exceptions import ValidationError
from internship_activity_tracker.application.supervisor_evaluation import (
    RATING_SCALE,
    list_parameters,
    list_ratings_for_intern,
    submit_rating,
    validate_parameter_key,
    validate_rating,
)
from internship_activity_tracker.infrastructure.database import Base
from internship_activity_tracker.infrastructure.models import Batch, MentorBatch, User


@pytest.fixture()
def session():
    engine = create_engine(
        "sqlite://",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )
    Base.metadata.create_all(engine)
    factory = sessionmaker(bind=engine, expire_on_commit=False)
    db = factory()
    yield db
    db.close()
    Base.metadata.drop_all(engine)
    engine.dispose()


@pytest.fixture()
def users(session):
    batch = Batch(name="Batch X", start_date="2026-01-01", end_date="2026-12-31")
    mentor = User(name="Mentor One", corpus_username="mentor1", role="mentor")
    intern = User(name="Intern One", corpus_username="intern1", role="intern", batch=batch)
    admin = User(name="Admin One", corpus_username="admin1", role="admin")
    outsider = User(name="Mentor Two", corpus_username="mentor2", role="mentor")
    session.add_all([batch, mentor, intern, admin, outsider])
    session.flush()
    session.add(MentorBatch(mentor_id=mentor.id, batch_id=batch.id))
    session.commit()
    return {"batch": batch, "mentor": mentor, "intern": intern, "admin": admin, "outsider": outsider}


def test_accepts_responsibility_parameter_is_listed():
    [parameter] = list_parameters()

    assert parameter["parameter_key"] == "accepts_responsibility"
    assert parameter["label"] == "Accepts responsibility"
    assert parameter["description"] == "Owns outcomes, including mistakes, without deflecting."
    assert parameter["rating_scale"] == list(RATING_SCALE)
    assert [signal["label"] for signal in parameter["supporting_signals"]] == [
        "Standup transparency",
        "Self-assigned issues",
        "Time-to-fix for bugs introduced by the intern",
    ]
    assert all(signal["available"] is False for signal in parameter["supporting_signals"])


def test_parameter_key_and_rating_validation_accept_expected_values():
    assert validate_parameter_key("accepts_responsibility") == "accepts_responsibility"
    for rating in RATING_SCALE:
        assert validate_rating(rating) == rating


def test_parameter_key_and_rating_validation_reject_unknown_values():
    with pytest.raises(ValidationError):
        validate_parameter_key("does_not_exist")
    with pytest.raises(ValidationError):
        validate_rating("five_stars")


def test_mentor_submits_and_updates_manual_rating(session, users):
    first = submit_rating(
        session,
        users["mentor"],
        intern_id=users["intern"].id,
        parameter_key="accepts_responsibility",
        rating="good",
    )
    second = submit_rating(
        session,
        users["mentor"],
        intern_id=users["intern"].id,
        parameter_key="accepts_responsibility",
        rating="excellent",
    )

    assert first["id"] == second["id"]
    assert second["parameter_key"] == "accepts_responsibility"
    assert second["rating"] == "excellent"
    assert second["mentor_id"] == users["mentor"].id
    assert second["intern_id"] == users["intern"].id


def test_intern_can_read_own_ratings(session, users):
    submit_rating(
        session,
        users["mentor"],
        intern_id=users["intern"].id,
        parameter_key="accepts_responsibility",
        rating="satisfactory",
    )

    ratings = list_ratings_for_intern(session, users["intern"], users["intern"].id)

    assert len(ratings) == 1
    assert ratings[0]["parameter_key"] == "accepts_responsibility"
    assert ratings[0]["rating"] == "satisfactory"


def test_unassigned_mentor_cannot_submit_rating(session, users):
    with pytest.raises(Exception, match="Only mentors assigned"):
        submit_rating(
            session,
            users["outsider"],
            intern_id=users["intern"].id,
            parameter_key="accepts_responsibility",
            rating="good",
        )


def test_api_lists_parameters_and_submits_rating(session, users):
    def override_db():
        yield session

    app.dependency_overrides[get_db] = override_db
    app.dependency_overrides[get_current_user] = lambda: users["mentor"]
    try:
        client = TestClient(app)

        parameters = client.get("/api/supervisor-evaluations/parameters")
        assert parameters.status_code == 200
        assert parameters.json()["parameters"][0]["label"] == "Accepts responsibility"

        created = client.post(
            "/api/supervisor-evaluations/ratings",
            json={
                "intern_id": users["intern"].id,
                "parameter_key": "accepts_responsibility",
                "rating": "needs_improvement",
            },
        )
        assert created.status_code == 201
        assert created.json()["rating"] == "needs_improvement"

        readonly = client.get(f"/api/supervisor-evaluations/interns/{users['intern'].id}/ratings")
        assert readonly.status_code == 200
        assert readonly.json()["ratings"][0]["parameter_key"] == "accepts_responsibility"
    finally:
        app.dependency_overrides.clear()
