from __future__ import annotations

from datetime import UTC, date, datetime, timedelta

import pytest
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

from internship_activity_tracker.application.exceptions import ConflictError, ForbiddenError
from internship_activity_tracker.application.worklog_faculty_approval_service import (
    list_my_faculty_reviews,
    list_pending_weeks,
    record_faculty_decision,
)
from internship_activity_tracker.infrastructure.database import Base
from internship_activity_tracker.infrastructure.models import User, WorklogDailyEntry


@pytest.fixture()
def session():
    engine = create_engine("sqlite:///:memory:")
    Base.metadata.create_all(engine)
    factory = sessionmaker(bind=engine, expire_on_commit=False)
    db = factory()
    yield db
    db.close()
    Base.metadata.drop_all(engine)
    engine.dispose()


def _make_user(session, name, role, **kw):
    user = User(name=name, corpus_username=name.lower(), role=role, **kw)
    session.add(user)
    session.flush()
    return user


def _add_self_approved_week(session, intern, week_start):
    for offset in range(5):
        session.add(
            WorklogDailyEntry(
                user_id=intern.id,
                work_date=week_start + timedelta(days=offset),
                status="self_approved",
                self_approved_at=datetime.now(UTC),
            )
        )
    session.flush()


def test_faculty_lists_only_assigned_ready_weeks(session):
    faculty = _make_user(session, "Faculty", "faculty")
    other_faculty = _make_user(session, "OtherFaculty", "faculty")
    intern = _make_user(session, "Intern", "intern", faculty_id=faculty.id)
    other_intern = _make_user(session, "OtherIntern", "intern", faculty_id=other_faculty.id)
    week_start = date(2026, 7, 6)
    _add_self_approved_week(session, intern, week_start)
    _add_self_approved_week(session, other_intern, week_start)

    weeks = list_pending_weeks(session, faculty)

    assert len(weeks) == 1
    assert weeks[0]["user_id"] == intern.id
    assert weeks[0]["week_start_date"] == week_start


def test_decision_requires_all_days_self_approved(session):
    faculty = _make_user(session, "Faculty", "faculty")
    intern = _make_user(session, "Intern", "intern", faculty_id=faculty.id)
    week_start = date(2026, 7, 6)
    for offset in range(4):
        session.add(
            WorklogDailyEntry(
                user_id=intern.id,
                work_date=week_start + timedelta(days=offset),
                status="self_approved",
            )
        )
    session.flush()

    with pytest.raises(ConflictError, match="All expected daily entries"):
        record_faculty_decision(session, faculty, intern.id, week_start, "approved")


def test_faculty_can_reject_assigned_week_and_intern_can_view_comments(session):
    faculty = _make_user(session, "Faculty", "faculty")
    intern = _make_user(session, "Intern", "intern", faculty_id=faculty.id)
    week_start = date(2026, 7, 6)
    _add_self_approved_week(session, intern, week_start)

    approval = record_faculty_decision(session, faculty, intern.id, week_start, "rejected", "Needs detail.")

    assert approval["status"] == "rejected"
    assert approval["comments"] == "Needs detail."
    assert list_my_faculty_reviews(session, intern)[0]["comments"] == "Needs detail."


def test_faculty_cannot_review_unassigned_intern(session):
    faculty = _make_user(session, "Faculty", "faculty")
    other_faculty = _make_user(session, "OtherFaculty", "faculty")
    intern = _make_user(session, "Intern", "intern", faculty_id=other_faculty.id)
    week_start = date(2026, 7, 6)
    _add_self_approved_week(session, intern, week_start)

    with pytest.raises(ForbiddenError, match="assigned to you"):
        record_faculty_decision(session, faculty, intern.id, week_start, "approved")
