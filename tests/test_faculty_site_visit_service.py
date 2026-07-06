"""Integration tests for faculty site visit service.

These tests require a running PostgreSQL instance (DATABASE_URL).
They are skipped automatically when the DB is unreachable (see conftest.py).
"""

from __future__ import annotations

import os
from datetime import date

import pytest
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

from internship_activity_tracker.application.exceptions import ConflictError, ForbiddenError
from internship_activity_tracker.application.faculty_site_visit_service import (
    list_intern_visits,
    list_visits,
    log_visit,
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


def _make_user(session, name: str, role: str, **kw) -> User:
    user = User(name=name, corpus_username=name.lower(), role=role, **kw)
    session.add(user)
    session.flush()
    return user


def test_faculty_logs_visit_for_assigned_intern(session):
    faculty = _make_user(session, "Faculty", "mentor")
    intern = _make_user(session, "Intern", "intern", faculty_id=faculty.id)

    visit = log_visit(
        session,
        faculty,
        user_id=intern.id,
        visit_date=date(2026, 7, 6),
        intern_present=True,
        remarks="Intern was working on assigned task.",
    )

    assert visit["user_id"] == intern.id
    assert visit["visited_by"] == faculty.id
    assert visit["intern_present"] is True
    assert visit["flagged"] is False


def test_absence_without_prior_intimation_is_flagged(session):
    faculty = _make_user(session, "Faculty", "mentor")
    intern = _make_user(session, "Intern", "intern", faculty_id=faculty.id)

    visit = log_visit(
        session,
        faculty,
        user_id=intern.id,
        visit_date=date(2026, 7, 6),
        intern_present=False,
        prior_intimation_given=False,
        remarks="Intern was absent during surprise check.",
    )

    assert visit["flagged"] is True


def test_absence_with_prior_intimation_is_not_flagged(session):
    faculty = _make_user(session, "Faculty", "mentor")
    intern = _make_user(session, "Intern", "intern", faculty_id=faculty.id)

    visit = log_visit(
        session,
        faculty,
        user_id=intern.id,
        visit_date=date(2026, 7, 6),
        intern_present=False,
        prior_intimation_given=True,
    )

    assert visit["flagged"] is False


def test_faculty_cannot_log_visit_for_unassigned_intern(session):
    faculty = _make_user(session, "Faculty", "mentor")
    other_faculty = _make_user(session, "OtherFaculty", "mentor")
    intern = _make_user(session, "Intern", "intern", faculty_id=other_faculty.id)

    with pytest.raises(ForbiddenError, match="assigned to you"):
        log_visit(
            session,
            faculty,
            user_id=intern.id,
            visit_date=date(2026, 7, 6),
            intern_present=True,
        )


def test_site_visit_can_only_target_interns(session):
    faculty = _make_user(session, "Faculty", "mentor")
    admin = _make_user(session, "Admin", "admin", faculty_id=faculty.id)

    with pytest.raises(ConflictError, match="only be logged for interns"):
        log_visit(
            session,
            faculty,
            user_id=admin.id,
            visit_date=date(2026, 7, 6),
            intern_present=True,
        )


def test_admin_can_view_flagged_visits(session):
    admin = _make_user(session, "Admin", "admin")
    faculty = _make_user(session, "Faculty", "mentor")
    intern = _make_user(session, "Intern", "intern", faculty_id=faculty.id)
    log_visit(
        session,
        faculty,
        user_id=intern.id,
        visit_date=date(2026, 7, 6),
        intern_present=False,
        prior_intimation_given=False,
    )

    visits = list_visits(session, admin, flagged_only=True)

    assert len(visits) == 1
    assert visits[0]["flagged"] is True


def test_intern_can_view_own_visit_records(session):
    faculty = _make_user(session, "Faculty", "mentor")
    intern = _make_user(session, "Intern", "intern", faculty_id=faculty.id)
    log_visit(
        session,
        faculty,
        user_id=intern.id,
        visit_date=date(2026, 7, 6),
        intern_present=True,
    )

    visits = list_intern_visits(session, intern, intern.id)

    assert len(visits) == 1
    assert visits[0]["user_id"] == intern.id
