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

from internship_activity_tracker.application.exceptions import ConflictError, ForbiddenError, NotFoundError
from internship_activity_tracker.application.hackathon_service import (
    add_phase,
    cancel_hackathon,
    create_hackathon,
    delete_phase,
    update_hackathon,
    update_phase,
)
from internship_activity_tracker.infrastructure.database import Base
from internship_activity_tracker.infrastructure.models import User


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
def mentor(session):
    return _make_user(session, "Mentor", "mentor")


def _create(session, admin, **kw):
    params = {
        "name": "Summer Hackathon",
        "description": "A hackathon",
        "start_date": START,
        "end_date": END,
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
    created = _create(session, admin)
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
    created = _create(session, admin)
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
