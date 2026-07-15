import os

import pytest
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

from internship_activity_tracker.application import deadline_intervention_service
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


def _make_user(session, name: str, username: str, role: str, batch_id: int | None = None) -> User:
    user = User(name=name, corpus_username=username, role=role, batch_id=batch_id)
    session.add(user)
    session.flush()
    return user


def _make_batch(session, name: str = "Batch A") -> Batch:
    batch = Batch(name=name)
    session.add(batch)
    session.flush()
    return batch


def _give_batch_access(session, mentor: User, batch_id: int) -> None:
    session.add(MentorBatch(mentor_id=mentor.id, batch_id=batch_id))
    session.flush()
    session.refresh(mentor)


def test_mentor_creates_intern_acknowledges_and_mentor_resolves(session):
    batch = _make_batch(session)
    mentor = _make_user(session, "Mentor", "mentor", "mentor")
    intern = _make_user(session, "Intern", "intern", "intern", batch_id=batch.id)
    _give_batch_access(session, mentor, batch.id)

    created = deadline_intervention_service.create_intervention(
        session,
        mentor,
        intern_id=intern.id,
        deadline_type="standup",
        reason="Missed standups for three consecutive days",
    )

    assert created["status"] == "open"
    assert created["intern_id"] == intern.id
    assert created["batch_id"] == batch.id

    acknowledged = deadline_intervention_service.acknowledge_intervention(session, intern, created["id"])
    assert acknowledged["status"] == "acknowledged"
    assert acknowledged["acknowledged_at"] is not None

    resolved = deadline_intervention_service.resolve_intervention(
        session,
        mentor,
        created["id"],
        resolution_note="Intern resumed daily standups",
    )
    assert resolved["status"] == "resolved"
    assert resolved["resolved_at"] is not None
    assert resolved["resolution_note"] == "Intern resumed daily standups"


def test_create_intervention_rejects_duplicate_open_deadline_type(session):
    batch = _make_batch(session)
    admin = _make_user(session, "Admin", "admin", "admin")
    intern = _make_user(session, "Intern", "intern", "intern", batch_id=batch.id)

    deadline_intervention_service.create_intervention(
        session,
        admin,
        intern_id=intern.id,
        deadline_type="worklog-self-approval",
        reason="Daily worklog approval is pending",
    )

    with pytest.raises(ConflictError):
        deadline_intervention_service.create_intervention(
            session,
            admin,
            intern_id=intern.id,
            deadline_type="worklog_self_approval",
            reason="Duplicate open intervention",
        )


def test_mentor_can_only_list_and_manage_assigned_batch_interventions(session):
    batch_a = _make_batch(session, "Batch A")
    batch_b = _make_batch(session, "Batch B")
    admin = _make_user(session, "Admin", "admin", "admin")
    mentor = _make_user(session, "Mentor", "mentor", "mentor")
    intern_a = _make_user(session, "Intern A", "intern_a", "intern", batch_id=batch_a.id)
    intern_b = _make_user(session, "Intern B", "intern_b", "intern", batch_id=batch_b.id)
    _give_batch_access(session, mentor, batch_a.id)

    visible = deadline_intervention_service.create_intervention(
        session,
        admin,
        intern_id=intern_a.id,
        deadline_type="standup",
        reason="Visible to assigned mentor",
    )
    hidden = deadline_intervention_service.create_intervention(
        session,
        admin,
        intern_id=intern_b.id,
        deadline_type="standup",
        reason="Hidden from unassigned mentor",
    )

    mentor_rows = deadline_intervention_service.list_interventions(session, mentor)
    assert [row["id"] for row in mentor_rows] == [visible["id"]]

    with pytest.raises(ForbiddenError):
        deadline_intervention_service.resolve_intervention(session, mentor, hidden["id"])


def test_only_assigned_intern_can_acknowledge(session):
    batch = _make_batch(session)
    admin = _make_user(session, "Admin", "admin", "admin")
    intern = _make_user(session, "Intern", "intern", "intern", batch_id=batch.id)
    other = _make_user(session, "Other", "other", "intern", batch_id=batch.id)
    intervention = deadline_intervention_service.create_intervention(
        session,
        admin,
        intern_id=intern.id,
        deadline_type="hours_pacing",
        reason="Behind expected internship hours pace",
    )

    with pytest.raises(ForbiddenError):
        deadline_intervention_service.acknowledge_intervention(session, other, intervention["id"])
