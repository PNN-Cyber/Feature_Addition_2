"""Integration tests for leave service.

These tests require a running PostgreSQL instance (DATABASE_URL).
They are skipped automatically when the DB is unreachable (see conftest.py).
"""

from __future__ import annotations

import os

import pytest
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

from internship_activity_tracker.application.batch_service import create_batch
from internship_activity_tracker.application.exceptions import ConflictError, ForbiddenError, NotFoundError
from internship_activity_tracker.application.leave_service import (
    create_holiday,
    create_leave_request,
    delete_holiday,
    get_leave_balance,
    get_leave_request,
    list_holidays,
    list_leave_requests,
    review_leave_request,
    update_holiday,
)
from internship_activity_tracker.infrastructure.database import Base
from internship_activity_tracker.infrastructure.models import MentorBatch, User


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


def _make_user(session, name, role, **kw):
    u = User(name=name, corpus_username=name.lower(), role=role, **kw)
    session.add(u)
    session.flush()
    return u


def _make_batch(session, admin, name):
    return create_batch(session, admin, name=name, start_date=None, end_date=None)


def _give_batch_access(session, mentor, batch_id):
    session.add(MentorBatch(mentor_id=mentor.id, batch_id=batch_id))
    session.flush()


# ── create_leave_request ──


class TestCreateLeaveRequest:
    def test_intern_applies(self, session):
        admin = _make_user(session, "Admin", "admin")
        batch = _make_batch(session, admin, "Summer 2025")
        intern = _make_user(session, "Intern", "intern", batch_id=batch["id"])
        session.flush()
        result = create_leave_request(
            session, intern, leave_type="privileged", start_date="2026-08-10", end_date="2026-08-11"
        )
        assert result["status"] == "pending"
        assert result["user_id"] == intern.id

    def test_mentor_cannot_apply(self, session):
        mentor = _make_user(session, "Mentor", "mentor")
        session.flush()
        with pytest.raises(ForbiddenError, match="Only interns"):
            create_leave_request(session, mentor, leave_type="sick", start_date="2026-08-10", end_date="2026-08-10")

    def test_invalid_leave_type_raises(self, session):
        intern = _make_user(session, "Intern", "intern")
        session.flush()
        with pytest.raises(ConflictError, match="leave_type"):
            create_leave_request(session, intern, leave_type="bogus", start_date="2026-08-10", end_date="2026-08-10")

    def test_end_before_start_raises(self, session):
        intern = _make_user(session, "Intern", "intern")
        session.flush()
        with pytest.raises(ConflictError, match="end_date"):
            create_leave_request(
                session, intern, leave_type="sick", start_date="2026-08-10", end_date="2026-08-09"
            )

    def test_half_day_must_be_single_date(self, session):
        intern = _make_user(session, "Intern", "intern")
        session.flush()
        with pytest.raises(ConflictError, match="Half-day"):
            create_leave_request(
                session,
                intern,
                leave_type="sick",
                start_date="2026-08-10",
                end_date="2026-08-11",
                half_day=True,
            )


# ── review_leave_request / balance ──


class TestReviewAndBalance:
    def test_approve_deducts_balance(self, session):
        admin = _make_user(session, "Admin", "admin")
        batch = _make_batch(session, admin, "Summer 2025")
        mentor = _make_user(session, "Mentor", "mentor", batch_id=batch["id"])
        _give_batch_access(session, mentor, batch["id"])
        intern = _make_user(session, "Intern", "intern", batch_id=batch["id"])
        session.flush()

        leave = create_leave_request(
            session, intern, leave_type="privileged", start_date="2026-08-10", end_date="2026-08-12"
        )
        review_leave_request(session, mentor, leave["id"], approve=True)

        balance = get_leave_balance(session, intern, year=2026)
        assert balance["privileged_taken"] == 3.0
        assert balance["privileged_remaining"] == 9.0

    def test_holiday_excluded_from_consumption(self, session):
        admin = _make_user(session, "Admin", "admin")
        batch = _make_batch(session, admin, "Summer 2025")
        intern = _make_user(session, "Intern", "intern", batch_id=batch["id"])
        session.flush()
        create_holiday(session, admin, date_str="2026-08-11", name="Test Holiday")

        leave = create_leave_request(
            session, intern, leave_type="sick", start_date="2026-08-10", end_date="2026-08-12"
        )
        review_leave_request(session, admin, leave["id"], approve=True)

        balance = get_leave_balance(session, intern, year=2026)
        assert balance["sick_taken"] == 2.0  # 3-day span minus 1 holiday

    def test_rejected_does_not_deduct(self, session):
        admin = _make_user(session, "Admin", "admin")
        intern = _make_user(session, "Intern", "intern")
        session.flush()
        leave = create_leave_request(
            session, intern, leave_type="sick", start_date="2026-08-10", end_date="2026-08-10"
        )
        review_leave_request(session, admin, leave["id"], approve=False)
        balance = get_leave_balance(session, intern, year=2026)
        assert balance["sick_taken"] == 0.0

    def test_cannot_review_twice(self, session):
        admin = _make_user(session, "Admin", "admin")
        intern = _make_user(session, "Intern", "intern")
        session.flush()
        leave = create_leave_request(
            session, intern, leave_type="sick", start_date="2026-08-10", end_date="2026-08-10"
        )
        review_leave_request(session, admin, leave["id"], approve=True)
        with pytest.raises(ConflictError, match="already been reviewed"):
            review_leave_request(session, admin, leave["id"], approve=True)

    def test_mentor_without_batch_access_cannot_review(self, session):
        admin = _make_user(session, "Admin", "admin")
        batch = _make_batch(session, admin, "Summer 2025")
        mentor = _make_user(session, "Mentor", "mentor")  # no batch access
        intern = _make_user(session, "Intern", "intern", batch_id=batch["id"])
        session.flush()
        leave = create_leave_request(
            session, intern, leave_type="sick", start_date="2026-08-10", end_date="2026-08-10"
        )
        with pytest.raises(ForbiddenError):
            review_leave_request(session, mentor, leave["id"], approve=True)

    def test_intern_cannot_view_other_balance(self, session):
        i1 = _make_user(session, "I1", "intern")
        i2 = _make_user(session, "I2", "intern")
        session.flush()
        with pytest.raises(ForbiddenError):
            get_leave_balance(session, i1, user_id=i2.id)


# ── list_leave_requests ──


class TestListLeaveRequests:
    def test_intern_sees_only_own(self, session):
        admin = _make_user(session, "Admin", "admin")
        batch = _make_batch(session, admin, "Summer 2025")
        i1 = _make_user(session, "I1", "intern", batch_id=batch["id"])
        i2 = _make_user(session, "I2", "intern", batch_id=batch["id"])
        session.flush()
        create_leave_request(session, i1, leave_type="sick", start_date="2026-08-10", end_date="2026-08-10")
        create_leave_request(session, i2, leave_type="sick", start_date="2026-08-10", end_date="2026-08-10")
        results = list_leave_requests(session, i1)
        assert len(results) == 1
        assert results[0]["user_id"] == i1.id

    def test_mentor_sees_only_assigned_batch(self, session):
        admin = _make_user(session, "Admin", "admin")
        b1 = _make_batch(session, admin, "B1")
        b2 = _make_batch(session, admin, "B2")
        mentor = _make_user(session, "Mentor", "mentor")
        _give_batch_access(session, mentor, b1["id"])
        i1 = _make_user(session, "I1", "intern", batch_id=b1["id"])
        i2 = _make_user(session, "I2", "intern", batch_id=b2["id"])
        session.flush()
        create_leave_request(session, i1, leave_type="sick", start_date="2026-08-10", end_date="2026-08-10")
        create_leave_request(session, i2, leave_type="sick", start_date="2026-08-10", end_date="2026-08-10")
        results = list_leave_requests(session, mentor)
        assert len(results) == 1
        assert results[0]["user_id"] == i1.id

    def test_admin_sees_all(self, session):
        admin = _make_user(session, "Admin", "admin")
        i1 = _make_user(session, "I1", "intern")
        i2 = _make_user(session, "I2", "intern")
        session.flush()
        create_leave_request(session, i1, leave_type="sick", start_date="2026-08-10", end_date="2026-08-10")
        create_leave_request(session, i2, leave_type="sick", start_date="2026-08-10", end_date="2026-08-10")
        assert len(list_leave_requests(session, admin)) == 2

    def test_filter_by_status(self, session):
        admin = _make_user(session, "Admin", "admin")
        intern = _make_user(session, "Intern", "intern")
        session.flush()
        leave = create_leave_request(
            session, intern, leave_type="sick", start_date="2026-08-10", end_date="2026-08-10"
        )
        create_leave_request(session, intern, leave_type="privileged", start_date="2026-09-01", end_date="2026-09-01")
        review_leave_request(session, admin, leave["id"], approve=True)
        approved = list_leave_requests(session, admin, status="approved")
        assert len(approved) == 1
        assert approved[0]["status"] == "approved"

    def test_get_leave_request_not_found(self, session):
        admin = _make_user(session, "Admin", "admin")
        session.flush()
        with pytest.raises(NotFoundError):
            get_leave_request(session, admin, 99999)


# ── holidays ──


class TestHolidays:
    def test_admin_creates_holiday(self, session):
        admin = _make_user(session, "Admin", "admin")
        session.flush()
        holiday = create_holiday(session, admin, date_str="2026-01-26", name="Republic Day")
        assert holiday["name"] == "Republic Day"

    def test_non_admin_cannot_create(self, session):
        intern = _make_user(session, "Intern", "intern")
        session.flush()
        with pytest.raises(ForbiddenError):
            create_holiday(session, intern, date_str="2026-01-26", name="Republic Day")

    def test_duplicate_date_raises(self, session):
        admin = _make_user(session, "Admin", "admin")
        session.flush()
        create_holiday(session, admin, date_str="2026-01-26", name="Republic Day")
        with pytest.raises(ConflictError, match="already exists"):
            create_holiday(session, admin, date_str="2026-01-26", name="Duplicate")

    def test_update_and_delete(self, session):
        admin = _make_user(session, "Admin", "admin")
        session.flush()
        holiday = create_holiday(session, admin, date_str="2026-01-26", name="Republic Day")
        updated = update_holiday(session, admin, holiday["id"], name="Republic Day (India)")
        assert updated["name"] == "Republic Day (India)"
        delete_holiday(session, admin, holiday["id"])
        assert list_holidays(session, year=2026) == []

    def test_list_filtered_by_year(self, session):
        admin = _make_user(session, "Admin", "admin")
        session.flush()
        create_holiday(session, admin, date_str="2026-01-26", name="Republic Day")
        create_holiday(session, admin, date_str="2027-01-26", name="Republic Day")
        assert len(list_holidays(session, year=2026)) == 1
