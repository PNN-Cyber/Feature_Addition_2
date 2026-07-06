"""Integration tests for volunteering profile entries.

These tests require a running PostgreSQL instance (DATABASE_URL).
They are skipped automatically when the DB is unreachable (see conftest.py).
"""

from __future__ import annotations

import os
from datetime import date

import pytest
from sqlalchemy import create_engine, inspect, select
from sqlalchemy.orm import sessionmaker

from internship_activity_tracker.application.exceptions import ConflictError, ForbiddenError, NotFoundError
from internship_activity_tracker.application.volunteering_service import (
    create_volunteering,
    delete_volunteering,
    get_my_volunteering,
    list_my_volunteering,
    list_user_volunteering,
    update_volunteering,
)
from internship_activity_tracker.infrastructure.database import Base
from internship_activity_tracker.infrastructure.models import Batch, MentorBatch, User, Volunteering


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


def _make_user(session, name, role="intern", **kw):
    user = User(name=name, corpus_username=name.lower(), role=role, **kw)
    session.add(user)
    session.flush()
    return user


def test_volunteering_table_matches_required_schema(session):
    inspector = inspect(session.bind)
    columns = {column["name"]: column for column in inspector.get_columns("volunteering")}
    assert set(columns) == {
        "id",
        "user_id",
        "organization",
        "role",
        "cause",
        "start_date",
        "end_date",
        "description",
    }
    indexes = {index["name"] for index in inspector.get_indexes("volunteering")}
    assert "ix_volunteering_user_id" in indexes


def test_create_list_get_update_delete_volunteering(session):
    intern = _make_user(session, "Intern")
    created = create_volunteering(
        session,
        intern,
        {
            "organization": "Swecha",
            "role": "Mentor",
            "cause": "Open source",
            "start_date": date(2026, 2, 1),
            "end_date": None,
            "description": "Helped interns onboard.",
        },
    )
    assert created["organization"] == "Swecha"
    assert created["status"] == "Currently volunteering"

    fetched = get_my_volunteering(session, intern, created["id"])
    assert fetched["id"] == created["id"]

    updated = update_volunteering(session, intern, created["id"], {"role": "Lead Mentor", "end_date": date(2026, 4, 1)})
    assert updated["role"] == "Lead Mentor"
    assert updated["end_date"] == "2026-04-01"
    assert updated["is_current"] is False

    assert len(list_my_volunteering(session, intern)) == 1
    delete_volunteering(session, intern, created["id"])
    with pytest.raises(NotFoundError):
        get_my_volunteering(session, intern, created["id"])


def test_entries_are_ordered_by_start_date_desc_with_nulls_last(session):
    intern = _make_user(session, "Intern")
    create_volunteering(session, intern, {"organization": "Older", "start_date": date(2025, 1, 1)})
    create_volunteering(session, intern, {"organization": "Current", "start_date": None})
    create_volunteering(session, intern, {"organization": "Newest", "start_date": date(2026, 1, 1)})

    entries = list_my_volunteering(session, intern)
    assert [entry["organization"] for entry in entries] == ["Newest", "Older", "Current"]


def test_users_cannot_access_another_users_entries(session):
    owner = _make_user(session, "Owner")
    other = _make_user(session, "Other")
    entry = create_volunteering(session, owner, {"organization": "Private Org"})

    with pytest.raises(NotFoundError):
        get_my_volunteering(session, other, entry["id"])
    with pytest.raises(NotFoundError):
        update_volunteering(session, other, entry["id"], {"role": "Intruder"})
    with pytest.raises(NotFoundError):
        delete_volunteering(session, other, entry["id"])


def test_validation_rejects_missing_organization_long_fields_and_bad_dates(session):
    intern = _make_user(session, "Intern")
    with pytest.raises(ConflictError, match="Organization is required"):
        create_volunteering(session, intern, {"organization": "  "})
    with pytest.raises(ConflictError, match="role cannot exceed"):
        create_volunteering(session, intern, {"organization": "Org", "role": "x" * 256})
    with pytest.raises(ConflictError, match="start_date"):
        create_volunteering(
            session,
            intern,
            {"organization": "Org", "start_date": date(2026, 5, 1), "end_date": date(2026, 4, 1)},
        )


def test_only_interns_can_modify_entries(session):
    mentor = _make_user(session, "Mentor", role="mentor")
    admin = _make_user(session, "Admin", role="admin")
    with pytest.raises(ForbiddenError, match="Only interns"):
        create_volunteering(session, mentor, {"organization": "Org"})
    with pytest.raises(ForbiddenError, match="Only interns"):
        create_volunteering(session, admin, {"organization": "Org"})


def test_mentor_and_admin_can_view_read_only_profile_entries(session):
    session.add(Batch(id=10, name="Batch 10"))
    session.flush()
    intern = _make_user(session, "Intern", batch_id=10)
    mentor = _make_user(session, "Mentor", role="mentor")
    admin = _make_user(session, "Admin", role="admin")
    outsider = _make_user(session, "Outsider", role="mentor")
    session.add(MentorBatch(mentor_id=mentor.id, batch_id=10))
    session.flush()
    create_volunteering(session, intern, {"organization": "Swecha"})

    assert len(list_user_volunteering(session, mentor, intern.id)) == 1
    assert len(list_user_volunteering(session, admin, intern.id)) == 1
    with pytest.raises(ForbiddenError):
        list_user_volunteering(session, outsider, intern.id)


def test_user_delete_cascades_volunteering_entries(session):
    intern = _make_user(session, "Intern")
    create_volunteering(session, intern, {"organization": "Swecha"})
    session.delete(intern)
    session.flush()

    assert session.scalars(select(Volunteering)).all() == []
