import os
from datetime import datetime, timezone

import pytest
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

from internship_activity_tracker.application.auth_service import sync_user_from_corpus
from internship_activity_tracker.application.batch_service import create_batch
from internship_activity_tracker.application.exceptions import ConflictError, ForbiddenError
from internship_activity_tracker.application.improvement_plan_service import (
    acknowledge_plan,
    check_for_correction,
    create_improvement_plan,
    get_plans,
    record_miss_event,
)
from internship_activity_tracker.infrastructure.database import Base
from internship_activity_tracker.infrastructure.models import ImprovementPlan, MentorBatch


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


def _make_admin(db, username="admin1"):
    user = sync_user_from_corpus(db, {"username": username, "full_name": f"Admin {username}"})
    user.role = "admin"
    db.flush()
    return user


def _make_mentor(db, username="mentor1", batch=None):
    mentor = sync_user_from_corpus(db, {"username": username, "full_name": f"Mentor {username}"})
    mentor.role = "mentor"
    if batch:
        assignment = MentorBatch(mentor_id=mentor.id, batch_id=batch["id"])
        db.add(assignment)
    db.flush()
    return mentor


def _make_intern(db, username="intern1", batch=None):
    intern = sync_user_from_corpus(db, {"username": username, "full_name": f"Intern {username}"})
    if batch:
        from internship_activity_tracker.application.user_service import set_self_batch

        set_self_batch(db, intern, batch["id"])
    return intern


def test_create_improvement_plan(session):
    admin = _make_admin(session)
    intern = _make_intern(session, "alice")

    plan = create_improvement_plan(session, admin, user_id=intern.id, deadline_type="standup")
    assert plan["user_id"] == intern.id
    assert plan["deadline_type"] == "standup"
    assert plan["status"] == "active"
    assert plan["corrected_at"] is None
    assert plan["consecutive_ontime_threshold"] == 3


def test_duplicate_active_plan_raises_conflict(session):
    admin = _make_admin(session)
    intern = _make_intern(session, "bob")

    create_improvement_plan(session, admin, user_id=intern.id, deadline_type="standup")
    with pytest.raises(ConflictError, match="already exists"):
        create_improvement_plan(session, admin, user_id=intern.id, deadline_type="standup")


def test_acknowledge_plan(session):
    admin = _make_admin(session)
    intern = _make_intern(session, "carol")

    plan = create_improvement_plan(session, admin, user_id=intern.id, deadline_type="task_submission")
    ack_time = datetime(2026, 7, 1, tzinfo=timezone.utc)
    updated = acknowledge_plan(session, admin, plan_id=plan["id"], acknowledged_at=ack_time)
    assert updated["acknowledged_at"] is not None
    assert updated["status"] == "active"


def test_intern_cannot_create_plan(session):
    intern = _make_intern(session, "dave")
    intern2 = _make_intern(session, "eve")

    with pytest.raises(ForbiddenError, match="Only mentors and admins"):
        create_improvement_plan(session, intern, user_id=intern2.id, deadline_type="standup")


def test_record_miss_event(session):
    admin = _make_admin(session)
    intern = _make_intern(session, "frank")

    event = record_miss_event(session, admin, user_id=intern.id, deadline_type="standup")
    assert event["user_id"] == intern.id
    assert event["deadline_type"] == "standup"
    assert event["was_ontime_next"] is None


def test_correction_detected(session):
    admin = _make_admin(session)
    intern = _make_intern(session, "grace")

    plan = create_improvement_plan(
        session, admin, user_id=intern.id, deadline_type="standup", consecutive_ontime_threshold=2
    )
    acknowledge_plan(session, admin, plan_id=plan["id"], acknowledged_at=datetime(2026, 7, 1, tzinfo=timezone.utc))

    record_miss_event(
        session, admin, user_id=intern.id, deadline_type="standup", missed_at=datetime(2026, 7, 2, tzinfo=timezone.utc)
    )
    record_miss_event(
        session, admin, user_id=intern.id, deadline_type="standup", missed_at=datetime(2026, 7, 3, tzinfo=timezone.utc)
    )

    result = check_for_correction(session, admin, plan_id=plan["id"])
    assert result.was_corrected is True
    assert result.consecutive_ontime_count >= 2

    plans = get_plans(session, admin, user_id=intern.id)
    corrected = [p for p in plans if p["status"] == "corrected"]
    assert len(corrected) == 1
    assert corrected[0]["corrected_at"] is not None


def test_correction_not_detected_when_below_threshold(session):
    admin = _make_admin(session)
    intern = _make_intern(session, "heidi")

    plan = create_improvement_plan(
        session, admin, user_id=intern.id, deadline_type="standup", consecutive_ontime_threshold=5
    )
    acknowledge_plan(session, admin, plan_id=plan["id"], acknowledged_at=datetime(2026, 7, 1, tzinfo=timezone.utc))

    record_miss_event(
        session, admin, user_id=intern.id, deadline_type="standup", missed_at=datetime(2026, 7, 2, tzinfo=timezone.utc)
    )
    record_miss_event(
        session, admin, user_id=intern.id, deadline_type="standup", missed_at=datetime(2026, 7, 3, tzinfo=timezone.utc)
    )

    result = check_for_correction(session, admin, plan_id=plan["id"])
    assert result.was_corrected is False
    assert result.consecutive_ontime_count < 5


def test_correction_requires_acknowledgment(session):
    admin = _make_admin(session)
    intern = _make_intern(session, "ivan")

    plan = create_improvement_plan(session, admin, user_id=intern.id, deadline_type="standup")
    result = check_for_correction(session, admin, plan_id=plan["id"])
    assert result.was_corrected is False
    assert "not been acknowledged" in result.message


def test_get_plans_filters_by_status(session):
    admin = _make_admin(session)
    intern = _make_intern(session, "jack")

    p1 = create_improvement_plan(session, admin, user_id=intern.id, deadline_type="standup")
    p2 = create_improvement_plan(session, admin, user_id=intern.id, deadline_type="weekly_report")

    plan_obj = session.get(ImprovementPlan, p2["id"])
    plan_obj.status = "corrected"
    plan_obj.corrected_at = datetime.now(timezone.utc)
    plan_obj.consecutive_ontime_count_at_resolution = 3
    session.flush()

    active = get_plans(session, admin, status="active")
    corrected = get_plans(session, admin, status="corrected")
    assert len(active) == 1
    assert len(corrected) == 1
    assert active[0]["id"] == p1["id"]
    assert corrected[0]["id"] == p2["id"]


def test_intern_sees_only_own_plans(session):
    admin = _make_admin(session)
    alice = _make_intern(session, "alice")
    bob = _make_intern(session, "bob")

    create_improvement_plan(session, admin, user_id=alice.id, deadline_type="standup")
    create_improvement_plan(session, admin, user_id=bob.id, deadline_type="standup")

    alice_plans = get_plans(session, alice)
    assert len(alice_plans) == 1
    assert alice_plans[0]["user_id"] == alice.id


def test_mentor_batch_scoping(session):
    admin = _make_admin(session)
    batch_a = create_batch(session, admin, name="Batch A", start_date="2026-01-01", end_date="2026-12-31")
    batch_b = create_batch(session, admin, name="Batch B", start_date="2026-01-01", end_date="2026-12-31")
    mentor = _make_mentor(session, "mentor_a", batch=batch_a)
    intern_b = _make_intern(session, "kate", batch=batch_b)

    with pytest.raises(ForbiddenError, match="You can only manage plans"):
        create_improvement_plan(session, mentor, user_id=intern_b.id, deadline_type="standup")
