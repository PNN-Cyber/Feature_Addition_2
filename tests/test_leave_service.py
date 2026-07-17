"""Integration tests for leave service.

These tests require a running PostgreSQL instance (DATABASE_URL).
They are skipped automatically when the DB is unreachable (see conftest.py).
"""

from __future__ import annotations

import os
from datetime import date, timedelta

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
    is_on_approved_leave,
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
    with engine.begin() as conn:
        from sqlalchemy import text

        conn.execute(text("CREATE EXTENSION IF NOT EXISTS postgis"))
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


# Helper to get dynamic future dates for tests
def _future_date(days: int) -> str:
    return (date.today() + timedelta(days=days)).isoformat()


# ── create_leave_request ──


class TestCreateLeaveRequest:
    def test_intern_applies(self, session):
        admin = _make_user(session, "Admin", "admin")
        batch = _make_batch(session, admin, "Summer 2025")
        intern = _make_user(session, "Intern", "intern", batch_id=batch["id"])
        session.flush()
        result = create_leave_request(
            session, intern, leave_type="privileged", start_date=_future_date(1), end_date=_future_date(2)
        )
        assert result["status"] == "pending"
        assert result["user_id"] == intern.id

    def test_mentor_cannot_apply(self, session):
        mentor = _make_user(session, "Mentor", "mentor")
        session.flush()
        with pytest.raises(ForbiddenError, match="Only interns"):
            create_leave_request(
                session, mentor, leave_type="sick", start_date=_future_date(1), end_date=_future_date(1)
            )

    def test_invalid_leave_type_raises(self, session):
        intern = _make_user(session, "Intern", "intern")
        session.flush()
        with pytest.raises(ConflictError, match="leave_type"):
            create_leave_request(
                session, intern, leave_type="bogus", start_date=_future_date(1), end_date=_future_date(1)
            )

    def test_end_before_start_raises(self, session):
        intern = _make_user(session, "Intern", "intern")
        session.flush()
        with pytest.raises(ConflictError, match="end_date"):
            create_leave_request(
                session, intern, leave_type="sick", start_date=_future_date(2), end_date=_future_date(1)
            )

    def test_half_day_must_be_single_date(self, session):
        intern = _make_user(session, "Intern", "intern")
        session.flush()
        with pytest.raises(ConflictError, match="Half-day"):
            create_leave_request(
                session,
                intern,
                leave_type="sick",
                start_date=_future_date(1),
                end_date=_future_date(2),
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
            session, intern, leave_type="privileged", start_date=_future_date(1), end_date=_future_date(3)
        )
        review_leave_request(session, mentor, leave["id"], approve=True)

        balance = get_leave_balance(session, intern, year=date.today().year)
        assert balance["privileged_taken"] == 3.0
        # Dynamic allocation defaults to 2.0 (since default working days = 30)
        # Shared pool remaining = 2.0 - 3.0 = -1.0
        assert balance["privileged_remaining"] == -1.0

    def test_holiday_excluded_from_consumption(self, session):
        admin = _make_user(session, "Admin", "admin")
        batch = _make_batch(session, admin, "Summer 2025")
        intern = _make_user(session, "Intern", "intern", batch_id=batch["id"])
        session.flush()

        holiday_date = _future_date(2)
        create_holiday(session, admin, date_str=holiday_date, name="Test Holiday")

        leave = create_leave_request(
            session, intern, leave_type="sick", start_date=_future_date(1), end_date=_future_date(3)
        )
        review_leave_request(session, admin, leave["id"], approve=True)

        balance = get_leave_balance(session, intern, year=date.today().year)
        assert balance["sick_taken"] == 2.0  # 3-day span minus 1 holiday

    def test_rejected_does_not_deduct(self, session):
        admin = _make_user(session, "Admin", "admin")
        intern = _make_user(session, "Intern", "intern")
        session.flush()
        leave = create_leave_request(
            session, intern, leave_type="sick", start_date=_future_date(1), end_date=_future_date(1)
        )
        review_leave_request(session, admin, leave["id"], approve=False)
        balance = get_leave_balance(session, intern, year=date.today().year)
        assert balance["sick_taken"] == 0.0

    def test_cannot_review_twice(self, session):
        admin = _make_user(session, "Admin", "admin")
        intern = _make_user(session, "Intern", "intern")
        session.flush()
        leave = create_leave_request(
            session, intern, leave_type="sick", start_date=_future_date(1), end_date=_future_date(1)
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
            session, intern, leave_type="sick", start_date=_future_date(1), end_date=_future_date(1)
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
        create_leave_request(session, i1, leave_type="sick", start_date=_future_date(1), end_date=_future_date(1))
        create_leave_request(session, i2, leave_type="sick", start_date=_future_date(1), end_date=_future_date(1))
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
        create_leave_request(session, i1, leave_type="sick", start_date=_future_date(1), end_date=_future_date(1))
        create_leave_request(session, i2, leave_type="sick", start_date=_future_date(1), end_date=_future_date(1))
        results = list_leave_requests(session, mentor)
        assert len(results) == 1
        assert results[0]["user_id"] == i1.id

    def test_admin_sees_all(self, session):
        admin = _make_user(session, "Admin", "admin")
        i1 = _make_user(session, "I1", "intern")
        i2 = _make_user(session, "I2", "intern")
        session.flush()
        create_leave_request(session, i1, leave_type="sick", start_date=_future_date(1), end_date=_future_date(1))
        create_leave_request(session, i2, leave_type="sick", start_date=_future_date(1), end_date=_future_date(1))
        assert len(list_leave_requests(session, admin)) == 2

    def test_filter_by_status(self, session):
        admin = _make_user(session, "Admin", "admin")
        intern = _make_user(session, "Intern", "intern")
        session.flush()
        leave = create_leave_request(
            session, intern, leave_type="sick", start_date=_future_date(1), end_date=_future_date(1)
        )
        create_leave_request(
            session, intern, leave_type="privileged", start_date=_future_date(2), end_date=_future_date(2)
        )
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


# ── new tests for duration-scaled allocation, lead-time and QR attendance ──


class TestDurationScaledAndConstraints:
    def test_duration_scaled_allocation_short(self, session):
        # < 6 weeks: 1 day per 4 weeks (20 working days)
        admin = _make_user(session, "Admin", "admin")
        # Let's make batch start and end cover 10 working days (2 weeks)
        # We start on Monday, end 2 weeks later on Friday
        # Let's say: 2026-10-05 (Monday) to 2026-10-16 (Friday)
        # Total working days = 10 days
        batch = create_batch(session, admin, name="Short Batch", start_date="2026-10-05", end_date="2026-10-16")
        intern = _make_user(session, "Intern Short", "intern", batch_id=batch["id"])
        session.flush()

        balance = get_leave_balance(session, intern, year=2026)
        # working_days = 10. Since < 30, allocation = 10 / 20.0 = 0.5
        assert balance["privileged_allocated"] == 0.5
        assert balance["sick_allocated"] == 0.5

    def test_duration_scaled_allocation_long(self, session):
        # >= 6 weeks: 2 days per 6 weeks (30 working days)
        admin = _make_user(session, "Admin", "admin")
        # Let's cover 45 working days (9 weeks)
        # 2026-10-05 (Monday) to 2026-12-04 (Friday) -> exactly 9 weeks -> 45 working days
        batch = create_batch(session, admin, name="Long Batch", start_date="2026-10-05", end_date="2026-12-04")
        intern = _make_user(session, "Intern Long", "intern", batch_id=batch["id"])
        session.flush()

        balance = get_leave_balance(session, intern, year=2026)
        # working_days = 45. Since >= 30, allocation = 45 / 15.0 = 3.0
        assert balance["privileged_allocated"] == 3.0
        assert balance["sick_allocated"] == 3.0

    def test_apply_lead_time_constraint(self, session):
        admin = _make_user(session, "Admin", "admin")
        batch = _make_batch(session, admin, "Summer 2025")
        intern = _make_user(session, "Intern", "intern", batch_id=batch["id"])
        session.flush()

        # Applying for leave today should fail
        today_str = date.today().isoformat()
        with pytest.raises(ConflictError, match="at least 1 day in advance"):
            create_leave_request(session, intern, leave_type="sick", start_date=today_str, end_date=today_str)

        # Applying for leave in the past should fail
        yesterday_str = (date.today() - timedelta(days=1)).isoformat()
        with pytest.raises(ConflictError, match="at least 1 day in advance"):
            create_leave_request(session, intern, leave_type="sick", start_date=yesterday_str, end_date=yesterday_str)

    def test_qr_attendance_integration(self, session):
        admin = _make_user(session, "Admin", "admin")
        batch = _make_batch(session, admin, "Summer 2025")
        intern = _make_user(session, "Intern", "intern", batch_id=batch["id"])
        session.flush()

        start_date_val = _future_date(2)
        end_date_val = _future_date(3)

        leave = create_leave_request(
            session, intern, leave_type="privileged", start_date=start_date_val, end_date=end_date_val
        )

        # Not approved yet
        assert not is_on_approved_leave(session, intern.id, start_date_val)

        # Approve it
        review_leave_request(session, admin, leave["id"], approve=True)

        # Now approved
        assert is_on_approved_leave(session, intern.id, start_date_val)
        assert is_on_approved_leave(session, intern.id, end_date_val)
        # Different date should return False
        other_date = _future_date(4)
        assert not is_on_approved_leave(session, intern.id, other_date)
