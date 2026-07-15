from datetime import date

import pytest
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

from internship_activity_tracker.application.exceptions import ForbiddenError, NotFoundError
from internship_activity_tracker.application.experience_service import (
    create_experience,
    delete_experience,
    update_experience,
)
from internship_activity_tracker.application.user_service import get_user_by_username
from internship_activity_tracker.infrastructure.database import Base
from internship_activity_tracker.infrastructure.models import Experience, User


@pytest.fixture()
def db():
    # Use SQLite in-memory database for fast, self-contained tests
    engine = create_engine("sqlite:///:memory:", connect_args={"check_same_thread": False})
    Base.metadata.create_all(engine)
    Session = sessionmaker(bind=engine, expire_on_commit=False)
    session = Session()
    yield session
    session.close()
    Base.metadata.drop_all(engine)
    engine.dispose()


def _make_user(db, name, role="intern"):
    u = User(name=name, corpus_username=name.lower().replace(" ", ""), role=role)
    db.add(u)
    db.flush()
    return u


def test_create_experience(db):
    user = _make_user(db, "John Doe")

    payload = {
        "title": "Software Engineer",
        "organization": "Google",
        "employment_type": "Internship",
        "location": "Mountain View, CA",
        "start_date": date(2025, 6, 1),
        "end_date": None,
        "description": "Working on Search.",
    }

    exp = create_experience(db, user.id, payload)

    assert exp["title"] == "Software Engineer"
    assert exp["organization"] == "Google"
    assert exp["user_id"] == user.id

    # Verify in DB
    db_exp = db.query(Experience).filter_by(id=exp["id"]).first()
    assert db_exp is not None
    assert db_exp.title == "Software Engineer"
    assert db_exp.start_date == date(2025, 6, 1)


def test_update_experience(db):
    user = _make_user(db, "John Doe")

    payload = {
        "title": "Intern",
        "organization": "Google",
        "start_date": date(2025, 6, 1),
    }
    exp = create_experience(db, user.id, payload)

    # Update as owner
    updated = update_experience(db, user.id, exp["id"], {"title": "SWE Intern", "location": "Remote"})
    assert updated["title"] == "SWE Intern"
    assert updated["location"] == "Remote"

    # Try updating as non-owner
    other_user = _make_user(db, "Jane Doe")
    with pytest.raises(ForbiddenError):
        update_experience(db, other_user.id, exp["id"], {"title": "Hacker"})

    # Try updating non-existent experience
    with pytest.raises(NotFoundError):
        update_experience(db, user.id, 9999, {"title": "Hacker"})


def test_delete_experience(db):
    user = _make_user(db, "John Doe")
    payload = {
        "title": "Intern",
        "organization": "Google",
        "start_date": date(2025, 6, 1),
    }
    exp = create_experience(db, user.id, payload)

    # Try deleting as non-owner
    other_user = _make_user(db, "Jane Doe")
    with pytest.raises(ForbiddenError):
        delete_experience(db, other_user.id, exp["id"])

    # Delete as owner
    delete_experience(db, user.id, exp["id"])
    assert db.query(Experience).filter_by(id=exp["id"]).first() is None

    # Try deleting non-existent experience
    with pytest.raises(NotFoundError):
        delete_experience(db, user.id, 9999)


def test_cascade_delete_user(db):
    user = _make_user(db, "John Doe")
    payload = {
        "title": "Intern",
        "organization": "Google",
        "start_date": date(2025, 6, 1),
    }
    exp = create_experience(db, user.id, payload)

    # Verify experience exists
    assert db.query(Experience).filter_by(id=exp["id"]).first() is not None

    # Delete user
    db.delete(user)
    db.commit()

    # Experience must be cascade deleted
    assert db.query(Experience).filter_by(id=exp["id"]).first() is None


def test_get_user_by_username_ordering(db):
    user = _make_user(db, "John Doe")

    # Create multiple experiences with different start dates
    exp1 = create_experience(
        db,
        user.id,
        {
            "title": "Exp 1",
            "organization": "Company A",
            "start_date": date(2023, 1, 1),
        },
    )
    exp2 = create_experience(
        db,
        user.id,
        {
            "title": "Exp 2",
            "organization": "Company B",
            "start_date": date(2025, 1, 1),
        },
    )
    exp3 = create_experience(
        db,
        user.id,
        {
            "title": "Exp 3",
            "organization": "Company C",
            "start_date": date(2024, 1, 1),
        },
    )

    db_user_dict = get_user_by_username(db, "johndoe")
    assert db_user_dict is not None

    experiences = db_user_dict["experiences"]
    assert len(experiences) == 3

    # Should be sorted by start_date descending (latest first)
    # Exp 2 (2025) -> Exp 3 (2024) -> Exp 1 (2023)
    assert experiences[0]["id"] == exp2["id"]
    assert experiences[1]["id"] == exp3["id"]
    assert experiences[2]["id"] == exp1["id"]
