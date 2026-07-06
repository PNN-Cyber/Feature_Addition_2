import os

import pytest
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

from internship_activity_tracker.application import deadline_reward_service
from internship_activity_tracker.application.exceptions import ConflictError, ForbiddenError
from internship_activity_tracker.infrastructure.database import Base
from internship_activity_tracker.infrastructure.models import Batch, MentorBatch, User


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


def _make_user(session, *, role: str, username: str, batch_id: int | None = None) -> User:
    user = User(name=username.title(), corpus_username=username, role=role, batch_id=batch_id)
    session.add(user)
    session.flush()
    return user


def _make_batch(session, name: str = "Batch A") -> Batch:
    batch = Batch(name=name)
    session.add(batch)
    session.flush()
    return batch


def _give_batch_access(session, mentor: User, batch: Batch) -> None:
    session.add(MentorBatch(mentor_id=mentor.id, batch_id=batch.id))
    session.flush()
    session.refresh(mentor)


def test_mentor_grants_reward_and_intern_lists_own_reward(session):
    batch = _make_batch(session)
    mentor = _make_user(session, role="mentor", username="mentor")
    intern = _make_user(session, role="intern", username="intern", batch_id=batch.id)
    _give_batch_access(session, mentor, batch)

    reward = deadline_reward_service.grant_reward(
        session,
        mentor,
        intern_id=intern.id,
        deadline_type="standup",
        reward_period_start="2026-07-01",
        reward_period_end="2026-07-07",
        evidence_note="Completed all standups after intervention.",
    )

    assert reward["intern_id"] == intern.id
    assert reward["batch_id"] == batch.id
    assert reward["deadline_type"] == "standup"
    assert reward["reward_key"] == "deadline_pattern_corrected"
    assert reward["evidence_note"] == "Completed all standups after intervention."

    visible = deadline_reward_service.list_rewards(session, intern)
    assert [item["id"] for item in visible] == [reward["id"]]


def test_duplicate_reward_period_raises_conflict(session):
    batch = _make_batch(session)
    mentor = _make_user(session, role="mentor", username="mentor")
    intern = _make_user(session, role="intern", username="intern", batch_id=batch.id)
    _give_batch_access(session, mentor, batch)

    kwargs = {
        "intern_id": intern.id,
        "deadline_type": "standup",
        "reward_period_start": "2026-07-01",
        "reward_period_end": "2026-07-07",
    }
    deadline_reward_service.grant_reward(session, mentor, **kwargs)

    with pytest.raises(ConflictError):
        deadline_reward_service.grant_reward(session, mentor, **kwargs)


def test_mentor_cannot_grant_or_list_outside_assigned_batch(session):
    assigned_batch = _make_batch(session, "Assigned")
    other_batch = _make_batch(session, "Other")
    mentor = _make_user(session, role="mentor", username="mentor")
    other_mentor = _make_user(session, role="mentor", username="other_mentor")
    intern = _make_user(session, role="intern", username="intern", batch_id=other_batch.id)
    _give_batch_access(session, mentor, assigned_batch)
    _give_batch_access(session, other_mentor, other_batch)

    reward = deadline_reward_service.grant_reward(
        session,
        other_mentor,
        intern_id=intern.id,
        deadline_type="hours_pacing",
        reward_period_start="2026-07-01",
        reward_period_end="2026-07-07",
    )

    with pytest.raises(ForbiddenError):
        deadline_reward_service.grant_reward(
            session,
            mentor,
            intern_id=intern.id,
            deadline_type="hours_pacing",
            reward_period_start="2026-07-08",
            reward_period_end="2026-07-14",
        )

    assert deadline_reward_service.list_rewards(session, mentor) == []
    assert [item["id"] for item in deadline_reward_service.list_rewards(session, other_mentor)] == [reward["id"]]


def test_invalid_reward_date_range_raises_value_error(session):
    batch = _make_batch(session)
    mentor = _make_user(session, role="mentor", username="mentor")
    intern = _make_user(session, role="intern", username="intern", batch_id=batch.id)
    _give_batch_access(session, mentor, batch)

    with pytest.raises(ValueError, match="reward_period_start"):
        deadline_reward_service.grant_reward(
            session,
            mentor,
            intern_id=intern.id,
            deadline_type="standup",
            reward_period_start="2026-07-08",
            reward_period_end="2026-07-07",
        )
