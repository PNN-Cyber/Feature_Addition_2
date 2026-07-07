from __future__ import annotations

from typing import Any

import pytest
from sqlalchemy import create_engine
from sqlalchemy.orm import Session, sessionmaker

from internship_activity_tracker.application import supervisor_evaluation_service
from internship_activity_tracker.application.exceptions import AppError, ForbiddenError
from internship_activity_tracker.infrastructure.database import Base
from internship_activity_tracker.infrastructure.models import Batch, MentorBatch, User


@pytest.fixture()
def session():
    engine = create_engine("sqlite+pysqlite:///:memory:")
    Base.metadata.create_all(engine)
    factory = sessionmaker(bind=engine, expire_on_commit=False)
    db: Session = factory()
    yield db
    db.close()
    engine.dispose()


def _users(session: Session) -> tuple[User, User, User]:
    batch = Batch(name="Summer 2026")
    session.add(batch)
    session.flush()
    mentor = User(name="Mentor", corpus_username="mentor", role="mentor")
    intern = User(name="Intern", corpus_username="intern", role="intern", batch_id=batch.id)
    outsider = User(name="Outsider", corpus_username="outsider", role="intern", batch_id=batch.id)
    session.add_all([mentor, intern, outsider])
    session.flush()
    session.add(MentorBatch(mentor_id=mentor.id, batch_id=batch.id))
    session.flush()
    return mentor, intern, outsider


def _payload(rating: str = "good") -> dict[str, Any]:
    return {
        "overall_performance": "excellent",
        "additional_comments": "Proactive throughout the internship.",
        "ratings": [{"parameter_key": "shows_initiative", "rating": rating}],
    }


def test_mentor_can_create_and_update_shows_initiative(session: Session) -> None:
    mentor, intern, _ = _users(session)

    created = supervisor_evaluation_service.save_evaluation(session, mentor, intern.id, _payload())
    updated = supervisor_evaluation_service.save_evaluation(session, mentor, intern.id, _payload("excellent"))

    assert created["id"] == updated["id"]
    assert updated["ratings"] == [
        {
            "parameter_key": "shows_initiative",
            "parameter_label": "Shows initiative",
            "rating": "excellent",
        }
    ]


def test_intern_can_read_own_evaluation_but_not_another(session: Session) -> None:
    mentor, intern, outsider = _users(session)
    supervisor_evaluation_service.save_evaluation(session, mentor, intern.id, _payload())

    result = supervisor_evaluation_service.get_evaluation(session, intern, intern.id)
    assert result["user_id"] == intern.id

    with pytest.raises(ForbiddenError, match="only view your own"):
        supervisor_evaluation_service.get_evaluation(session, outsider, intern.id)


def test_invalid_parameter_and_rating_are_rejected(session: Session) -> None:
    mentor, intern, _ = _users(session)
    invalid_parameter = _payload()
    invalid_parameter["ratings"][0]["parameter_key"] = "unknown"
    with pytest.raises(AppError, match="Unknown supervisor evaluation parameter"):
        supervisor_evaluation_service.save_evaluation(session, mentor, intern.id, invalid_parameter)

    with pytest.raises(AppError, match="Invalid supervisor evaluation rating"):
        supervisor_evaluation_service.save_evaluation(session, mentor, intern.id, _payload("outstanding"))


def test_non_mentor_cannot_evaluate(session: Session) -> None:
    _, intern, outsider = _users(session)
    with pytest.raises(ForbiddenError, match="Only mentors"):
        supervisor_evaluation_service.save_evaluation(session, outsider, intern.id, _payload())
