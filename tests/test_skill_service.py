import os

import pytest
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

from internship_activity_tracker.application.auth_service import sync_user_from_corpus
from internship_activity_tracker.application.batch_service import create_batch
from internship_activity_tracker.application.exceptions import ConflictError, ForbiddenError
from internship_activity_tracker.application.skill_service import (
    compute_skill_growth,
    get_assessments,
    submit_assessment,
    submit_assessments_bulk,
)
from internship_activity_tracker.infrastructure.database import Base
from internship_activity_tracker.infrastructure.models import MentorBatch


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


def _make_mentor(db, username="mentor1", batch=None):
    mentor = sync_user_from_corpus(db, {"username": username, "full_name": f"Mentor {username}"})
    mentor.role = "mentor"
    if batch:
        assignment = MentorBatch(mentor_id=mentor.id, batch_id=batch["id"])
        db.add(assignment)
    db.flush()
    return mentor


def _make_admin(db, username="admin1"):
    user = sync_user_from_corpus(db, {"username": username, "full_name": f"Admin {username}"})
    user.role = "admin"
    db.flush()
    return user


def _make_intern(db, username="intern1", batch=None):
    intern = sync_user_from_corpus(db, {"username": username, "full_name": f"Intern {username}"})
    if batch:
        from internship_activity_tracker.application.user_service import set_self_batch

        set_self_batch(db, intern, batch["id"])
    return intern


def test_submit_baseline_assessment(session):
    admin = _make_admin(session)
    intern = _make_intern(session, "alice")

    result = submit_assessment(session, admin, user_id=intern.id, skill_name="Python", proficiency=2, phase="baseline")
    assert result["skill_name"] == "Python"
    assert result["proficiency"] == 2
    assert result["phase"] == "baseline"
    assert result["user_id"] == intern.id
    assert result["assessed_by"] == admin.id


def test_submit_final_assessment(session):
    admin = _make_admin(session)
    intern = _make_intern(session, "bob")

    result = submit_assessment(session, admin, user_id=intern.id, skill_name="Git", proficiency=3, phase="final")
    assert result["phase"] == "final"
    assert result["proficiency"] == 3


def test_immutability_raises_conflict(session):
    admin = _make_admin(session)
    intern = _make_intern(session, "carol")

    submit_assessment(session, admin, user_id=intern.id, skill_name="Python", proficiency=1, phase="baseline")
    with pytest.raises(ConflictError, match="already assessed"):
        submit_assessment(session, admin, user_id=intern.id, skill_name="Python", proficiency=2, phase="baseline")


def test_baseline_and_final_are_separate(session):
    admin = _make_admin(session)
    intern = _make_intern(session, "dave")

    b = submit_assessment(session, admin, user_id=intern.id, skill_name="Python", proficiency=1, phase="baseline")
    f = submit_assessment(session, admin, user_id=intern.id, skill_name="Python", proficiency=4, phase="final")
    assert b["phase"] == "baseline"
    assert f["phase"] == "final"


def test_intern_cannot_submit(session):
    intern = _make_intern(session, "eve")
    intern2 = _make_intern(session, "frank")

    with pytest.raises(ForbiddenError, match="Only mentors and admins"):
        submit_assessment(session, intern, user_id=intern2.id, skill_name="Python", proficiency=2, phase="baseline")


def test_mentor_cannot_assess_outside_batch(session):
    admin = _make_admin(session)
    batch_a = create_batch(session, admin, name="Batch A", start_date="2026-01-01", end_date="2026-12-31")
    batch_b = create_batch(session, admin, name="Batch B", start_date="2026-01-01", end_date="2026-12-31")
    mentor = _make_mentor(session, "mentor_a", batch=batch_a)
    intern_b = _make_intern(session, "grace", batch=batch_b)

    with pytest.raises(ForbiddenError, match="You can only assess interns in your assigned batches"):
        submit_assessment(session, mentor, user_id=intern_b.id, skill_name="Python", proficiency=2, phase="baseline")


def test_bulk_submit(session):
    admin = _make_admin(session)
    intern = _make_intern(session, "heidi")

    assessments = [
        {"user_id": intern.id, "skill_name": "Python", "proficiency": 2},
        {"user_id": intern.id, "skill_name": "Git", "proficiency": 1},
        {"user_id": intern.id, "skill_name": "Communication", "proficiency": 3},
    ]
    results = submit_assessments_bulk(session, admin, assessments=assessments, phase="baseline")
    assert len(results) == 3
    assert {r["skill_name"] for r in results} == {"Python", "Git", "Communication"}


def test_get_assessments_filters_by_phase(session):
    admin = _make_admin(session)
    intern = _make_intern(session, "ivan")

    submit_assessment(session, admin, user_id=intern.id, skill_name="Python", proficiency=1, phase="baseline")
    submit_assessment(session, admin, user_id=intern.id, skill_name="Python", proficiency=4, phase="final")

    baselines = get_assessments(session, admin, phase="baseline")
    finals = get_assessments(session, admin, phase="final")
    assert len(baselines) == 1
    assert len(finals) == 1
    assert baselines[0]["phase"] == "baseline"
    assert finals[0]["phase"] == "final"


def test_intern_sees_only_own_assessments(session):
    admin = _make_admin(session)
    alice = _make_intern(session, "alice")
    bob = _make_intern(session, "bob")

    submit_assessment(session, admin, user_id=alice.id, skill_name="Python", proficiency=3, phase="baseline")
    submit_assessment(session, admin, user_id=bob.id, skill_name="Python", proficiency=2, phase="baseline")

    alice_results = get_assessments(session, alice)
    assert len(alice_results) == 1
    assert alice_results[0]["user_id"] == alice.id

    with pytest.raises(ForbiddenError):
        get_assessments(session, alice, user_id=bob.id)


def test_compute_growth_basic(session):
    admin = _make_admin(session)
    intern = _make_intern(session, "jack")

    submit_assessment(session, admin, user_id=intern.id, skill_name="Python", proficiency=1, phase="baseline")
    submit_assessment(session, admin, user_id=intern.id, skill_name="Python", proficiency=3, phase="final")
    submit_assessment(session, admin, user_id=intern.id, skill_name="Git", proficiency=2, phase="baseline")
    submit_assessment(session, admin, user_id=intern.id, skill_name="Docker", proficiency=2, phase="final")

    growth = compute_skill_growth(session, admin, user_id=intern.id)
    assert growth.user_id == intern.id
    assert growth.user_name == "Intern jack"
    assert len(growth.deltas) == 3

    delta_map = {d.skill_name: d for d in growth.deltas}
    assert delta_map["Python"].delta == 2
    assert delta_map["Python"].delta_label == "+2"
    assert delta_map["Git"].delta is None
    assert delta_map["Git"].baseline_proficiency == 2
    assert delta_map["Git"].final_proficiency is None
    assert delta_map["Docker"].delta is None
    assert delta_map["Docker"].baseline_proficiency is None
    assert delta_map["Docker"].final_proficiency == 2

    assert growth.summary["improved"] == 1
    assert growth.summary["unchanged"] == 0
    assert growth.summary["new_in_final"] == 1
    assert growth.summary["not_assessed_in_final"] == 1


def test_compute_growth_no_change(session):
    admin = _make_admin(session)
    intern = _make_intern(session, "kate")

    submit_assessment(session, admin, user_id=intern.id, skill_name="Python", proficiency=2, phase="baseline")
    submit_assessment(session, admin, user_id=intern.id, skill_name="Python", proficiency=2, phase="final")

    growth = compute_skill_growth(session, admin, user_id=intern.id)
    assert growth.summary["improved"] == 0
    assert growth.summary["unchanged"] == 1
    assert growth.deltas[0].delta == 0
