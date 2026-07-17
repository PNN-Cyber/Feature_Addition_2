"""Integration tests for hackathon CRUD service.

These tests require a running PostgreSQL instance (DATABASE_URL).
They are skipped automatically when the DB is unreachable (see conftest.py).
"""

from __future__ import annotations

import os
from datetime import datetime, timedelta

import pytest
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

from internship_activity_tracker.application.exceptions import (
    BadRequestError,
    ConflictError,
    ForbiddenError,
    NotFoundError,
)
from internship_activity_tracker.application.hackathon_service import (
    add_phase,
    cancel_hackathon,
    create_hackathon,
    delete_phase,
    get_hackathon,
    get_leaderboard,
    list_hackathons,
    list_my_submissions,
    list_submissions,
    register_for_hackathon,
    score_submission,
    submit_work,
    unregister_from_hackathon,
    update_hackathon,
    update_phase,
)
from internship_activity_tracker.infrastructure.database import Base
from internship_activity_tracker.infrastructure.models import Batch, User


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


# ── helpers ──

START = datetime(2026, 8, 1, 9, 0)
END = datetime(2026, 8, 10, 18, 0)


def _make_user(session, name, role):
    u = User(name=name, corpus_username=name.lower(), role=role)
    session.add(u)
    session.flush()
    return u


@pytest.fixture()
def admin(session):
    return _make_user(session, "Admin", "admin")


@pytest.fixture()
def intern(session):
    return _make_user(session, "Intern", "intern")


@pytest.fixture()
def intern2(session):
    return _make_user(session, "Intern2", "intern")


@pytest.fixture()
def mentor(session):
    return _make_user(session, "Mentor", "mentor")


def _create(session, admin, **kw):
    params = {
        "name": "Summer Hackathon",
        "description": "A hackathon",
        "start_date": START,
        "end_date": END + timedelta(days=10),
        "max_team_size": 4,
    }
    params.update(kw)
    return create_hackathon(session, admin, **params)


# ── create ──


def test_create_hackathon_starts_in_draft(session, admin):
    result = _create(session, admin)

    assert result["name"] == "Summer Hackathon"
    assert result["status"] == "draft"
    assert result["created_by"] == admin.id
    assert result["max_team_size"] == 4
    assert result["phases"] == []
    assert result["participant_count"] == 0


@pytest.mark.parametrize("role", ["intern", "mentor"])
def test_create_hackathon_is_admin_only(session, request, role):
    actor = request.getfixturevalue(role)
    with pytest.raises(ForbiddenError):
        _create(session, actor)


def test_create_hackathon_rejects_end_before_start(session, admin):
    with pytest.raises(ConflictError):
        _create(session, admin, start_date=END, end_date=START)


def test_create_hackathon_rejects_equal_start_and_end(session, admin):
    with pytest.raises(ConflictError):
        _create(session, admin, start_date=START, end_date=START)


def test_create_hackathon_rejects_blank_name(session, admin):
    with pytest.raises(ConflictError):
        _create(session, admin, name="   ")


# ── update ──


def test_update_hackathon_changes_only_supplied_fields(session, admin):
    created = _create(session, admin)

    result = update_hackathon(session, admin, hackathon_id=created["id"], name="Renamed")

    assert result["name"] == "Renamed"
    assert result["description"] == "A hackathon"
    assert result["max_team_size"] == 4


def test_update_hackathon_rejects_unknown_status(session, admin):
    created = _create(session, admin)
    with pytest.raises(ConflictError):
        update_hackathon(session, admin, hackathon_id=created["id"], status="bogus")


def test_update_hackathon_accepts_known_status(session, admin):
    created = _create(session, admin)

    result = update_hackathon(session, admin, hackathon_id=created["id"], status="active")

    assert result["status"] == "active"


def test_update_hackathon_rejects_inverted_window(session, admin):
    created = _create(session, admin)
    with pytest.raises(ConflictError):
        update_hackathon(session, admin, hackathon_id=created["id"], end_date=START - timedelta(days=1))


def test_update_hackathon_is_admin_only(session, admin, intern):
    created = _create(session, admin)
    with pytest.raises(ForbiddenError):
        update_hackathon(session, intern, hackathon_id=created["id"], name="Nope")


def test_update_missing_hackathon_raises_not_found(session, admin):
    with pytest.raises(NotFoundError):
        update_hackathon(session, admin, hackathon_id=9999, name="Nope")


def test_update_window_cannot_orphan_existing_phase(session, admin):
    created = _create(session, admin, end_date=END)
    add_phase(
        session,
        admin,
        hackathon_id=created["id"],
        name="Ideation",
        description=None,
        order=0,
        submission_deadline=END - timedelta(days=1),
    )

    # Pulling end_date back before the phase deadline would strand the phase.
    with pytest.raises(ConflictError):
        update_hackathon(session, admin, hackathon_id=created["id"], end_date=START + timedelta(days=1))


# ── soft delete ──


def test_cancel_hackathon_sets_status_and_keeps_row(session, admin):
    created = _create(session, admin)

    result = cancel_hackathon(session, admin, created["id"])

    assert result["status"] == "cancelled"
    # Still retrievable — soft delete, not a row removal.
    assert update_hackathon(session, admin, hackathon_id=created["id"], name="Still here")["name"] == "Still here"


def test_cancel_hackathon_is_admin_only(session, admin, mentor):
    created = _create(session, admin)
    with pytest.raises(ForbiddenError):
        cancel_hackathon(session, mentor, created["id"])


# ── phases ──


def test_add_phase_within_window(session, admin):
    created = _create(session, admin)

    phase = add_phase(
        session,
        admin,
        hackathon_id=created["id"],
        name="Ideation",
        description="Pitch it",
        order=0,
        submission_deadline=START + timedelta(days=1),
        max_score=50.0,
    )

    assert phase["name"] == "Ideation"
    assert phase["hackathon_id"] == created["id"]
    assert phase["max_score"] == 50.0


@pytest.mark.parametrize("deadline", [START - timedelta(days=1), END + timedelta(days=1)])
def test_add_phase_rejects_deadline_outside_window(session, admin, deadline):
    created = _create(session, admin, end_date=END)
    with pytest.raises(ConflictError):
        add_phase(
            session,
            admin,
            hackathon_id=created["id"],
            name="Ideation",
            description=None,
            order=0,
            submission_deadline=deadline,
        )


def test_add_phase_is_admin_only(session, admin, intern):
    created = _create(session, admin)
    with pytest.raises(ForbiddenError):
        add_phase(
            session,
            intern,
            hackathon_id=created["id"],
            name="Ideation",
            description=None,
            order=0,
            submission_deadline=START + timedelta(days=1),
        )


def test_phases_are_returned_in_order(session, admin):
    created = _create(session, admin)
    for order, name in ((2, "Demo"), (0, "Ideation"), (1, "Build")):
        add_phase(
            session,
            admin,
            hackathon_id=created["id"],
            name=name,
            description=None,
            order=order,
            submission_deadline=START + timedelta(days=1),
        )

    result = update_hackathon(session, admin, hackathon_id=created["id"], name="Summer Hackathon")

    assert [p["name"] for p in result["phases"]] == ["Ideation", "Build", "Demo"]


def test_update_phase_rejects_deadline_outside_window(session, admin):
    created = _create(session, admin, end_date=END)
    phase = add_phase(
        session,
        admin,
        hackathon_id=created["id"],
        name="Ideation",
        description=None,
        order=0,
        submission_deadline=START + timedelta(days=1),
    )

    with pytest.raises(ConflictError):
        update_phase(
            session,
            admin,
            hackathon_id=created["id"],
            phase_id=phase["id"],
            submission_deadline=END + timedelta(days=5),
        )


def test_update_phase_changes_supplied_fields(session, admin):
    created = _create(session, admin)
    phase = add_phase(
        session,
        admin,
        hackathon_id=created["id"],
        name="Ideation",
        description=None,
        order=0,
        submission_deadline=START + timedelta(days=1),
    )

    result = update_phase(session, admin, hackathon_id=created["id"], phase_id=phase["id"], name="Pitch", order=3)

    assert result["name"] == "Pitch"
    assert result["order"] == 3


def test_delete_phase_removes_it(session, admin):
    created = _create(session, admin)
    phase = add_phase(
        session,
        admin,
        hackathon_id=created["id"],
        name="Ideation",
        description=None,
        order=0,
        submission_deadline=START + timedelta(days=1),
    )

    delete_phase(session, admin, created["id"], phase["id"])

    result = update_hackathon(session, admin, hackathon_id=created["id"], name="Summer Hackathon")
    assert result["phases"] == []


def test_delete_phase_is_admin_only(session, admin, intern):
    created = _create(session, admin)
    phase = add_phase(
        session,
        admin,
        hackathon_id=created["id"],
        name="Ideation",
        description=None,
        order=0,
        submission_deadline=START + timedelta(days=1),
    )

    with pytest.raises(ForbiddenError):
        delete_phase(session, intern, created["id"], phase["id"])


def test_phase_from_another_hackathon_is_not_found(session, admin):
    first = _create(session, admin)
    second = _create(session, admin, name="Other Hackathon")
    phase = add_phase(
        session,
        admin,
        hackathon_id=first["id"],
        name="Ideation",
        description=None,
        order=0,
        submission_deadline=START + timedelta(days=1),
    )

    with pytest.raises(NotFoundError):
        delete_phase(session, admin, second["id"], phase["id"])


# ── list / get ──


def test_list_hackathons_returns_all(session, admin):
    _create(session, admin)
    _create(session, admin, name="Hack 2")

    result = list_hackathons(session, admin)

    assert result["total"] == 2
    assert len(result["hackathons"]) == 2


def test_list_hackathons_filter_by_status(session, admin):
    _create(session, admin)
    h2 = _create(session, admin, name="Active Hack")
    update_hackathon(session, admin, hackathon_id=h2["id"], status="active")

    result = list_hackathons(session, admin, status="active")

    assert result["total"] == 1
    assert result["hackathons"][0]["name"] == "Active Hack"


def test_list_hackathons_invalid_status(session, admin):
    with pytest.raises(ConflictError):
        list_hackathons(session, admin, status="bogus")


def test_list_hackathons_shows_is_registered(session, admin, intern):
    created = _create(session, admin)
    register_for_hackathon(session, intern, created["id"])

    result = list_hackathons(session, intern)

    assert result["hackathons"][0]["is_registered"] is True


def test_get_hackathon_returns_detail(session, admin):
    created = _create(session, admin)
    add_phase(
        session,
        admin,
        hackathon_id=created["id"],
        name="Ideation",
        description="Pitch it",
        order=0,
        submission_deadline=START + timedelta(days=1),
    )

    result = get_hackathon(session, admin, created["id"])

    assert result["id"] == created["id"]
    assert len(result["phases"]) == 1
    assert result["phases"][0]["name"] == "Ideation"


def test_get_hackathon_not_found(session, admin):
    with pytest.raises(NotFoundError):
        get_hackathon(session, admin, 9999)


# ── status transitions ──


def test_update_hackathon_rejects_invalid_transition(session, admin):
    created = _create(session, admin)
    update_hackathon(session, admin, hackathon_id=created["id"], status="active")

    with pytest.raises(ConflictError, match="Cannot transition status from 'active' to 'draft'"):
        update_hackathon(session, admin, hackathon_id=created["id"], status="draft")


def test_cancel_already_cancelled_raises_error(session, admin):
    created = _create(session, admin)
    cancel_hackathon(session, admin, created["id"])

    with pytest.raises(ConflictError, match="already cancelled"):
        cancel_hackathon(session, admin, created["id"])


# ── registrations ──


def test_register_for_hackathon(session, admin, intern):
    created = _create(session, admin)

    reg = register_for_hackathon(session, intern, created["id"])

    assert reg["hackathon_id"] == created["id"]
    assert reg["user_id"] == intern.id
    assert "registered_at" in reg


def test_register_for_hackathon_already_registered(session, admin, intern):
    created = _create(session, admin)
    register_for_hackathon(session, intern, created["id"])

    with pytest.raises(ConflictError, match="already registered"):
        register_for_hackathon(session, intern, created["id"])


def test_register_for_hackathon_completed(session, admin, intern):
    created = _create(session, admin)
    update_hackathon(session, admin, hackathon_id=created["id"], status="active")
    update_hackathon(session, admin, hackathon_id=created["id"], status="completed")

    with pytest.raises(ConflictError, match="Cannot register"):
        register_for_hackathon(session, intern, created["id"])


def test_register_for_hackathon_admin_only(session, admin):
    created = _create(session, admin)
    with pytest.raises(ForbiddenError):
        register_for_hackathon(session, admin, created["id"])


def test_unregister_from_hackathon(session, admin, intern):
    created = _create(session, admin)
    register_for_hackathon(session, intern, created["id"])

    unregister_from_hackathon(session, intern, created["id"])

    # Should be able to re-register
    register_for_hackathon(session, intern, created["id"])


def test_unregister_not_registered(session, admin, intern):
    created = _create(session, admin)

    with pytest.raises(ConflictError, match="not registered"):
        unregister_from_hackathon(session, intern, created["id"])


# ── submissions ──


def test_submit_work(session, admin, intern):
    created = _create(session, admin)
    update_hackathon(session, admin, hackathon_id=created["id"], status="active")
    phase = add_phase(
        session,
        admin,
        hackathon_id=created["id"],
        name="Ideation",
        description=None,
        order=0,
        submission_deadline=END + timedelta(hours=1),
    )
    register_for_hackathon(session, intern, created["id"])

    sub = submit_work(
        session,
        intern,
        hackathon_id=created["id"],
        phase_id=phase["id"],
        file_urls=["https://example.com/submit.pdf"],
        notes="My submission",
    )

    assert sub["phase_id"] == phase["id"]
    assert sub["user_id"] == intern.id
    assert sub["file_urls"] == ["https://example.com/submit.pdf"]
    assert sub["notes"] == "My submission"
    assert sub["score"] is None


def test_submit_work_not_registered(session, admin, intern):
    created = _create(session, admin)
    update_hackathon(session, admin, hackathon_id=created["id"], status="active")
    phase = add_phase(
        session,
        admin,
        hackathon_id=created["id"],
        name="Ideation",
        description=None,
        order=0,
        submission_deadline=START + timedelta(days=1),
    )

    with pytest.raises(ConflictError, match="not registered"):
        submit_work(session, intern, hackathon_id=created["id"], phase_id=phase["id"])


def test_submit_work_already_submitted(session, admin, intern):
    created = _create(session, admin)
    update_hackathon(session, admin, hackathon_id=created["id"], status="active")
    phase = add_phase(
        session,
        admin,
        hackathon_id=created["id"],
        name="Ideation",
        description=None,
        order=0,
        submission_deadline=END + timedelta(hours=1),
    )
    register_for_hackathon(session, intern, created["id"])
    submit_work(session, intern, hackathon_id=created["id"], phase_id=phase["id"])

    with pytest.raises(ConflictError, match="already submitted"):
        submit_work(session, intern, hackathon_id=created["id"], phase_id=phase["id"])


def test_submit_work_inactive_hackathon(session, admin, intern):
    created = _create(session, admin)
    phase = add_phase(
        session,
        admin,
        hackathon_id=created["id"],
        name="Ideation",
        description=None,
        order=0,
        submission_deadline=START + timedelta(days=1),
    )
    register_for_hackathon(session, intern, created["id"])

    with pytest.raises(ConflictError, match="only submit to an active"):
        submit_work(session, intern, hackathon_id=created["id"], phase_id=phase["id"])


def test_submit_work_intern_only(session, admin, mentor):
    created = _create(session, admin)
    with pytest.raises(ForbiddenError):
        submit_work(session, mentor, hackathon_id=created["id"], phase_id=999)


def test_list_submissions_admin_sees_all(session, admin, intern):
    created = _create(session, admin)
    update_hackathon(session, admin, hackathon_id=created["id"], status="active")
    phase = add_phase(
        session,
        admin,
        hackathon_id=created["id"],
        name="Ideation",
        description=None,
        order=0,
        submission_deadline=END + timedelta(hours=1),
    )
    register_for_hackathon(session, intern, created["id"])
    submit_work(session, intern, hackathon_id=created["id"], phase_id=phase["id"])

    subs = list_submissions(session, admin, hackathon_id=created["id"], phase_id=phase["id"])

    assert len(subs) == 1


def test_list_submissions_intern_sees_own_only(session, admin, intern):
    other_intern = _make_user(session, "OtherIntern", "intern")
    created = _create(session, admin)
    update_hackathon(session, admin, hackathon_id=created["id"], status="active")
    phase = add_phase(
        session,
        admin,
        hackathon_id=created["id"],
        name="Ideation",
        description=None,
        order=0,
        submission_deadline=END + timedelta(hours=1),
    )
    register_for_hackathon(session, intern, created["id"])
    register_for_hackathon(session, other_intern, created["id"])
    submit_work(session, intern, hackathon_id=created["id"], phase_id=phase["id"])
    submit_work(session, other_intern, hackathon_id=created["id"], phase_id=phase["id"])

    subs = list_submissions(session, intern, hackathon_id=created["id"], phase_id=phase["id"])

    assert len(subs) == 1
    assert subs[0]["user_id"] == intern.id


# ── scoring ──


def test_score_submission(session, admin, intern):
    created = _create(session, admin)
    update_hackathon(session, admin, hackathon_id=created["id"], status="active")
    phase = add_phase(
        session,
        admin,
        hackathon_id=created["id"],
        name="Ideation",
        description=None,
        order=0,
        submission_deadline=END + timedelta(hours=1),
        max_score=100.0,
    )
    register_for_hackathon(session, intern, created["id"])
    sub = submit_work(session, intern, hackathon_id=created["id"], phase_id=phase["id"])

    result = score_submission(
        session,
        admin,
        hackathon_id=created["id"],
        phase_id=phase["id"],
        submission_id=sub["id"],
        score=85.0,
    )

    assert result["score"] == 85.0
    assert result["evaluator_id"] == admin.id
    assert result["evaluated_at"] is not None


def test_score_submission_exceeds_max(session, admin, intern):
    created = _create(session, admin)
    update_hackathon(session, admin, hackathon_id=created["id"], status="active")
    phase = add_phase(
        session,
        admin,
        hackathon_id=created["id"],
        name="Ideation",
        description=None,
        order=0,
        submission_deadline=END + timedelta(hours=1),
        max_score=100.0,
    )
    register_for_hackathon(session, intern, created["id"])
    sub = submit_work(session, intern, hackathon_id=created["id"], phase_id=phase["id"])

    with pytest.raises(ConflictError, match="cannot exceed"):
        score_submission(
            session,
            admin,
            hackathon_id=created["id"],
            phase_id=phase["id"],
            submission_id=sub["id"],
            score=150.0,
        )


def test_score_submission_not_found(session, admin):
    created = _create(session, admin)
    phase = add_phase(
        session,
        admin,
        hackathon_id=created["id"],
        name="Ideation",
        description=None,
        order=0,
        submission_deadline=START + timedelta(days=1),
    )

    with pytest.raises(NotFoundError):
        score_submission(
            session,
            admin,
            hackathon_id=created["id"],
            phase_id=phase["id"],
            submission_id=9999,
            score=50.0,
        )


def test_score_submission_mentor_can_score(session, admin, mentor, intern):
    created = _create(session, admin)
    update_hackathon(session, admin, hackathon_id=created["id"], status="active")
    phase = add_phase(
        session,
        admin,
        hackathon_id=created["id"],
        name="Ideation",
        description=None,
        order=0,
        submission_deadline=END + timedelta(hours=1),
    )
    register_for_hackathon(session, intern, created["id"])
    sub = submit_work(session, intern, hackathon_id=created["id"], phase_id=phase["id"])

    result = score_submission(
        session,
        mentor,
        hackathon_id=created["id"],
        phase_id=phase["id"],
        submission_id=sub["id"],
        score=75.0,
    )

    assert result["score"] == 75.0


def test_score_submission_forbidden_for_intern(session, admin, intern, intern2):
    created = _create(session, admin)
    update_hackathon(session, admin, hackathon_id=created["id"], status="active")
    phase = add_phase(
        session,
        admin,
        hackathon_id=created["id"],
        name="Ideation",
        description=None,
        order=0,
        submission_deadline=END + timedelta(hours=1),
    )
    register_for_hackathon(session, intern, created["id"])
    sub = submit_work(session, intern, hackathon_id=created["id"], phase_id=phase["id"])

    with pytest.raises(ForbiddenError):
        score_submission(
            session,
            intern2,
            hackathon_id=created["id"],
            phase_id=phase["id"],
            submission_id=sub["id"],
            score=50.0,
        )


# ── leaderboard ──


def test_get_leaderboard(session, admin, intern):
    other = _make_user(session, "Other", "intern")
    created = _create(session, admin)
    update_hackathon(session, admin, hackathon_id=created["id"], status="active")
    phase = add_phase(
        session,
        admin,
        hackathon_id=created["id"],
        name="Ideation",
        description=None,
        order=0,
        submission_deadline=END + timedelta(hours=1),
        max_score=100.0,
    )
    for u in (intern, other):
        register_for_hackathon(session, u, created["id"])
        sub = submit_work(session, u, hackathon_id=created["id"], phase_id=phase["id"])
        score_submission(
            session,
            admin,
            hackathon_id=created["id"],
            phase_id=phase["id"],
            submission_id=sub["id"],
            score=90.0 if u == intern else 80.0,
        )

    result = get_leaderboard(session, admin, created["id"])

    assert result["hackathon_id"] == created["id"]
    assert len(result["entries"]) == 2
    assert result["entries"][0]["rank"] == 1
    assert result["entries"][0]["total_score"] == 90.0
    assert result["entries"][1]["total_score"] == 80.0


def test_get_leaderboard_empty(session, admin):
    created = _create(session, admin)

    result = get_leaderboard(session, admin, created["id"])

    assert result["entries"] == []


# ── #139: listing/detail features ──


def test_list_hackathons_paginated(session, admin):
    for i in range(5):
        _create(session, admin, name=f"Hack {i}")

    result = list_hackathons(session, admin, page=1, per_page=2)

    assert result["total"] == 5
    assert len(result["hackathons"]) == 2
    assert result["page"] == 1
    assert result["per_page"] == 2
    assert result["total_pages"] == 3


def test_list_hackathons_page_out_of_range(session, admin):
    _create(session, admin)

    result = list_hackathons(session, admin, page=10, per_page=20)

    assert result["hackathons"] == []
    assert result["total"] == 1


def test_list_hackathons_filter_by_batch_id(session, admin):
    batch = Batch(id=1, name="Batch 1")
    session.add(batch)
    session.flush()
    _create(session, admin, name="No batch")
    _create(session, admin, name="Batched", batch_id=1)

    result = list_hackathons(session, admin, batch_id=1)

    assert result["total"] == 1
    assert result["hackathons"][0]["name"] == "Batched"
    assert result["hackathons"][0]["batch_id"] == 1


def test_list_hackathons_virtual_status_upcoming(session, admin):
    far_future = datetime(2099, 6, 1, 9, 0)
    created = _create(session, admin)
    update_hackathon(session, admin, hackathon_id=created["id"], status="active")
    _create(session, admin, name="Future Hack", start_date=far_future, end_date=datetime(2099, 6, 10, 18, 0))

    result = list_hackathons(session, admin, status="upcoming")

    assert result["total"] == 1
    assert result["hackathons"][0]["name"] == "Future Hack"


def test_list_hackathons_virtual_status_past(session, admin):
    past_start = datetime(2020, 1, 1, 9, 0)
    past_end = datetime(2020, 1, 10, 18, 0)
    created = _create(session, admin, name="Past Hack", start_date=past_start, end_date=past_end)
    update_hackathon(session, admin, hackathon_id=created["id"], status="active")
    update_hackathon(session, admin, hackathon_id=created["id"], status="completed")

    result = list_hackathons(session, admin, status="past")

    assert result["total"] == 1


def test_create_hackathon_with_batch_id(session, admin):
    batch = Batch(id=5, name="Batch 5")
    session.add(batch)
    session.flush()
    result = _create(session, admin, batch_id=5)

    assert result["batch_id"] == 5


def test_update_hackathon_batch_id(session, admin):
    batch = Batch(id=10, name="Batch 10")
    session.add(batch)
    session.flush()
    created = _create(session, admin)

    result = update_hackathon(session, admin, hackathon_id=created["id"], batch_id=10)

    assert result["batch_id"] == 10


def test_get_hackathon_includes_is_registered(session, admin, intern):
    created = _create(session, admin)
    register_for_hackathon(session, intern, created["id"])

    result = get_hackathon(session, intern, created["id"])

    assert result["is_registered"] is True


def test_get_hackathon_not_registered(session, admin, intern):
    created = _create(session, admin)

    result = get_hackathon(session, intern, created["id"])

    assert result["is_registered"] is False


def test_get_hackathon_phase_has_remaining_time(session, admin):
    created = _create(session, admin)
    add_phase(
        session,
        admin,
        hackathon_id=created["id"],
        name="Ideation",
        description=None,
        order=0,
        submission_deadline=END + timedelta(days=2),
    )

    result = get_hackathon(session, admin, created["id"])

    assert result["phases"][0]["remaining_time"] is not None
    assert "remaining" in result["phases"][0]["remaining_time"]


def test_get_hackathon_phase_submission_status(session, admin, intern):
    created = _create(session, admin)
    update_hackathon(session, admin, hackathon_id=created["id"], status="active")
    phase = add_phase(
        session,
        admin,
        hackathon_id=created["id"],
        name="Ideation",
        description=None,
        order=0,
        submission_deadline=END + timedelta(hours=1),
    )
    register_for_hackathon(session, intern, created["id"])
    submit_work(session, intern, hackathon_id=created["id"], phase_id=phase["id"])

    result = get_hackathon(session, intern, created["id"])

    assert result["phases"][0]["submission_status"] == "submitted"


def test_get_hackathon_phase_submission_scored(session, admin, intern):
    created = _create(session, admin)
    update_hackathon(session, admin, hackathon_id=created["id"], status="active")
    phase = add_phase(
        session,
        admin,
        hackathon_id=created["id"],
        name="Ideation",
        description=None,
        order=0,
        submission_deadline=END + timedelta(hours=1),
    )
    register_for_hackathon(session, intern, created["id"])
    sub = submit_work(session, intern, hackathon_id=created["id"], phase_id=phase["id"])
    score_submission(
        session,
        admin,
        hackathon_id=created["id"],
        phase_id=phase["id"],
        submission_id=sub["id"],
        score=90.0,
    )

    result = get_hackathon(session, intern, created["id"])

    assert result["phases"][0]["submission_status"] == "scored"


# ── #144: locations ──


def test_upsert_location_creates(session, admin):
    from internship_activity_tracker.application.hackathon_location_service import upsert_location

    created = create_hackathon(session, admin, name="Test Hack", description=None, start_date=START, end_date=END)
    result = upsert_location(
        session,
        admin,
        hackathon_id=created["id"],
        venue_name="Venue A",
        longitude=80.0,
        latitude=13.0,
        address="123 Main St",
    )

    assert result["venue_name"] == "Venue A"
    assert result["longitude"] == 80.0
    assert result["latitude"] == 13.0
    assert result["address"] == "123 Main St"


def test_upsert_location_updates(session, admin):
    from internship_activity_tracker.application.hackathon_location_service import upsert_location

    created = create_hackathon(session, admin, name="Test Hack", description=None, start_date=START, end_date=END)
    upsert_location(session, admin, hackathon_id=created["id"], venue_name="Old", longitude=10.0, latitude=20.0)

    result = upsert_location(
        session,
        admin,
        hackathon_id=created["id"],
        venue_name="New Venue",
        longitude=30.0,
        latitude=40.0,
    )

    assert result["venue_name"] == "New Venue"
    assert result["longitude"] == 30.0
    assert result["latitude"] == 40.0


def test_upsert_location_admin_only(session, admin, intern):
    from internship_activity_tracker.application.hackathon_location_service import upsert_location

    created = create_hackathon(session, admin, name="Test Hack", description=None, start_date=START, end_date=END)
    with pytest.raises(ForbiddenError):
        upsert_location(session, intern, hackathon_id=created["id"], venue_name="Nope", longitude=0, latitude=0)


def test_get_location(session, admin):
    from internship_activity_tracker.application.hackathon_location_service import get_location, upsert_location

    created = create_hackathon(session, admin, name="Test Hack", description=None, start_date=START, end_date=END)
    upsert_location(session, admin, hackathon_id=created["id"], venue_name="Venue", longitude=80.0, latitude=13.0)

    result = get_location(session, admin, created["id"])

    assert result["venue_name"] == "Venue"


def test_get_location_not_found(session, admin):
    from internship_activity_tracker.application.hackathon_location_service import get_location

    created = create_hackathon(session, admin, name="Test Hack", description=None, start_date=START, end_date=END)
    with pytest.raises(NotFoundError):
        get_location(session, admin, created["id"])


def test_delete_location(session, admin):
    from internship_activity_tracker.application.hackathon_location_service import (
        delete_location,
        upsert_location,
    )

    created = create_hackathon(session, admin, name="Test Hack", description=None, start_date=START, end_date=END)
    upsert_location(session, admin, hackathon_id=created["id"], venue_name="Venue", longitude=0, latitude=0)
    delete_location(session, admin, created["id"])

    from internship_activity_tracker.application.hackathon_location_service import get_location

    with pytest.raises(NotFoundError):
        get_location(session, admin, created["id"])


# ── #140: registration/submission refinements ──


def test_register_after_start_date_is_blocked(session, admin, intern):
    past_start = datetime(2020, 1, 1, 9, 0)
    created = _create(session, admin, start_date=past_start, end_date=datetime(2020, 6, 1, 18, 0))

    with pytest.raises(ConflictError, match="already started"):
        register_for_hackathon(session, intern, created["id"])


def test_register_with_team_id(session, admin, intern):
    from internship_activity_tracker.application.team_service import create_team
    from internship_activity_tracker.infrastructure.models import Batch as BatchModel

    batch = BatchModel(name="Hack Batch")
    session.add(batch)
    session.flush()
    team = create_team(session, admin, name="Hack Team", batch_id=batch.id)
    future_start = datetime(2099, 8, 1, 9, 0)
    created = _create(session, admin, start_date=future_start, end_date=datetime(2099, 8, 10, 18, 0))

    reg = register_for_hackathon(session, intern, created["id"], team_id=team["id"])

    assert reg["team_id"] == team["id"]


def test_register_with_nonexistent_team(session, admin, intern):
    future_start = datetime(2099, 8, 1, 9, 0)
    created = _create(session, admin, start_date=future_start, end_date=datetime(2099, 8, 10, 18, 0))

    with pytest.raises(NotFoundError):
        register_for_hackathon(session, intern, created["id"], team_id=9999)


def test_submit_work_after_deadline_returns_400(session, admin, intern):
    created = _create(session, admin)
    register_for_hackathon(session, intern, created["id"])

    # Move hackathon window to be in progress so we can set a past deadline within the window
    now = datetime.now()
    past_start = now - timedelta(days=2)
    future_end = now + timedelta(days=2)
    update_hackathon(
        session,
        admin,
        hackathon_id=created["id"],
        start_date=past_start,
        end_date=future_end,
        status="active",
    )

    phase = add_phase(
        session,
        admin,
        hackathon_id=created["id"],
        name="Ideation",
        description=None,
        order=0,
        submission_deadline=now - timedelta(days=1),
    )

    with pytest.raises(BadRequestError, match="deadline"):
        submit_work(session, intern, hackathon_id=created["id"], phase_id=phase["id"])


def test_list_my_submissions(session, admin, intern):
    created = _create(session, admin)
    update_hackathon(session, admin, hackathon_id=created["id"], status="active")
    p1 = add_phase(
        session,
        admin,
        hackathon_id=created["id"],
        name="Ideation",
        description=None,
        order=0,
        submission_deadline=END + timedelta(hours=1),
    )
    p2 = add_phase(
        session,
        admin,
        hackathon_id=created["id"],
        name="Build",
        description=None,
        order=1,
        submission_deadline=END + timedelta(hours=2),
    )
    register_for_hackathon(session, intern, created["id"])
    submit_work(session, intern, hackathon_id=created["id"], phase_id=p1["id"])
    submit_work(session, intern, hackathon_id=created["id"], phase_id=p2["id"])

    subs = list_my_submissions(session, intern, created["id"])

    assert len(subs) == 2
    assert {s["phase_id"] for s in subs} == {p1["id"], p2["id"]}


def test_list_my_submissions_excludes_others(session, admin, intern):
    other = _make_user(session, "Other", "intern")
    created = _create(session, admin)
    update_hackathon(session, admin, hackathon_id=created["id"], status="active")
    p1 = add_phase(
        session,
        admin,
        hackathon_id=created["id"],
        name="Ideation",
        description=None,
        order=0,
        submission_deadline=END + timedelta(hours=1),
    )
    register_for_hackathon(session, intern, created["id"])
    register_for_hackathon(session, other, created["id"])
    submit_work(session, other, hackathon_id=created["id"], phase_id=p1["id"])

    subs = list_my_submissions(session, intern, created["id"])

    assert subs == []
