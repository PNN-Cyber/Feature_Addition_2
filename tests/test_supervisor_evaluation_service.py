"""Integration tests for supervisor evaluation service.

These tests require a running PostgreSQL instance (DATABASE_URL).
They are skipped automatically when the DB is unreachable (see conftest.py).
"""

from __future__ import annotations

import os

import pytest
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

from internship_activity_tracker.application.batch_service import create_batch
from internship_activity_tracker.application.exceptions import ConflictError, ForbiddenError
from internship_activity_tracker.application.supervisor_evaluation_service import (
    SUPERVISOR_EVALUATION_PARAMETERS,
    get_evaluation_for_intern,
    list_evaluations,
    upsert_evaluation,
)
from internship_activity_tracker.infrastructure.database import Base
from internship_activity_tracker.infrastructure.models import MentorBatch, User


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


def _make_user(session, name: str, role: str, **kw) -> User:
    user = User(name=name, corpus_username=name.lower(), role=role, **kw)
    session.add(user)
    session.flush()
    return user


def _make_ratings(value: str = "good") -> dict[str, str]:
    return dict.fromkeys(SUPERVISOR_EVALUATION_PARAMETERS, value)


def _make_batch(session, admin: User, name: str) -> dict:
    return create_batch(session, admin, name=name, start_date=None, end_date=None)


def _give_batch_access(session, mentor: User, batch_id: int) -> None:
    session.add(MentorBatch(mentor_id=mentor.id, batch_id=batch_id))
    session.flush()


def test_mentor_creates_supervisor_evaluation(session):
    admin = _make_user(session, "Admin", "admin")
    batch = _make_batch(session, admin, "Summer 2026")
    mentor = _make_user(session, "Mentor", "mentor")
    intern = _make_user(session, "Intern", "intern", batch_id=batch["id"])
    _give_batch_access(session, mentor, batch["id"])

    result = upsert_evaluation(
        session,
        mentor,
        user_id=intern.id,
        ratings=_make_ratings("excellent"),
        overall_performance="excellent",
        additional_comments="Strong performance.",
    )

    assert result["user_id"] == intern.id
    assert result["evaluated_by"] == mentor.id
    assert len(result["ratings"]) == 23
    assert result["ratings"]["shows_good_judgment"] == "excellent"
    assert {
        "parameter_key": "shows_good_judgment",
        "label": "Shows good judgment",
        "rating": "excellent",
    } in result["rating_parameters"]
    assert result["score"] == 100.0


def test_upsert_updates_existing_evaluation(session):
    admin = _make_user(session, "Admin", "admin")
    batch = _make_batch(session, admin, "Summer 2026")
    mentor = _make_user(session, "Mentor", "mentor")
    intern = _make_user(session, "Intern", "intern", batch_id=batch["id"])
    _give_batch_access(session, mentor, batch["id"])

    first = upsert_evaluation(session, mentor, user_id=intern.id, ratings=_make_ratings("good"))
    second = upsert_evaluation(session, mentor, user_id=intern.id, ratings=_make_ratings("satisfactory"))

    assert second["id"] == first["id"]
    assert set(second["ratings"].values()) == {"satisfactory"}


def test_missing_parameter_is_rejected(session):
    admin = _make_user(session, "Admin", "admin")
    batch = _make_batch(session, admin, "Summer 2026")
    mentor = _make_user(session, "Mentor", "mentor")
    intern = _make_user(session, "Intern", "intern", batch_id=batch["id"])
    _give_batch_access(session, mentor, batch["id"])
    ratings = _make_ratings()
    ratings.pop("dependability")

    with pytest.raises(ConflictError, match="Missing supervisor evaluation parameters"):
        upsert_evaluation(session, mentor, user_id=intern.id, ratings=ratings)


def test_shows_good_judgment_is_required_parameter():
    assert "shows_good_judgment" in SUPERVISOR_EVALUATION_PARAMETERS


def test_unknown_parameter_is_rejected(session):
    admin = _make_user(session, "Admin", "admin")
    batch = _make_batch(session, admin, "Summer 2026")
    mentor = _make_user(session, "Mentor", "mentor")
    intern = _make_user(session, "Intern", "intern", batch_id=batch["id"])
    _give_batch_access(session, mentor, batch["id"])
    ratings = _make_ratings()
    ratings["unknown_parameter"] = "good"

    with pytest.raises(ConflictError, match="Unknown supervisor evaluation parameters"):
        upsert_evaluation(session, mentor, user_id=intern.id, ratings=ratings)


def test_invalid_rating_is_rejected(session):
    admin = _make_user(session, "Admin", "admin")
    batch = _make_batch(session, admin, "Summer 2026")
    mentor = _make_user(session, "Mentor", "mentor")
    intern = _make_user(session, "Intern", "intern", batch_id=batch["id"])
    _give_batch_access(session, mentor, batch["id"])
    ratings = _make_ratings()
    ratings["dependability"] = "average"

    with pytest.raises(ConflictError, match="dependability must be one of"):
        upsert_evaluation(session, mentor, user_id=intern.id, ratings=ratings)


def test_mentor_without_batch_access_cannot_evaluate(session):
    admin = _make_user(session, "Admin", "admin")
    batch = _make_batch(session, admin, "Summer 2026")
    mentor = _make_user(session, "Mentor", "mentor")
    intern = _make_user(session, "Intern", "intern", batch_id=batch["id"])

    with pytest.raises(ForbiddenError, match="do not have access"):
        upsert_evaluation(session, mentor, user_id=intern.id, ratings=_make_ratings())


def test_intern_can_view_own_evaluation(session):
    admin = _make_user(session, "Admin", "admin")
    batch = _make_batch(session, admin, "Summer 2026")
    mentor = _make_user(session, "Mentor", "mentor")
    intern = _make_user(session, "Intern", "intern", batch_id=batch["id"])
    _give_batch_access(session, mentor, batch["id"])
    upsert_evaluation(session, mentor, user_id=intern.id, ratings=_make_ratings())

    result = get_evaluation_for_intern(session, intern, intern.id)

    assert result["user_id"] == intern.id
    assert {
        "parameter_key": "shows_good_judgment",
        "label": "Shows good judgment",
        "rating": "good",
    } in result["rating_parameters"]


def test_admin_lists_all_evaluations(session):
    admin = _make_user(session, "Admin", "admin")
    batch = _make_batch(session, admin, "Summer 2026")
    mentor = _make_user(session, "Mentor", "mentor")
    intern = _make_user(session, "Intern", "intern", batch_id=batch["id"])
    _give_batch_access(session, mentor, batch["id"])
    upsert_evaluation(session, mentor, user_id=intern.id, ratings=_make_ratings())

    results = list_evaluations(session, admin)

    assert len(results) == 1
    assert results[0]["user_id"] == intern.id
