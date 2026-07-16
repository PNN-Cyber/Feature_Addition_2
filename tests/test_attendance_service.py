import os
from datetime import date, datetime

import pytest
from sqlalchemy import create_engine, text
from sqlalchemy.orm import sessionmaker

from internship_activity_tracker.application.attendance_service import (
    get_attendance_for_date,
    get_attendance_for_user,
    scan_login,
    scan_logout,
)
from internship_activity_tracker.application.exceptions import AppError, NotFoundError
from internship_activity_tracker.infrastructure.database import Base
from internship_activity_tracker.infrastructure.models import Attendance, User


@pytest.fixture()
def session():
    url = os.environ["DATABASE_URL"]
    engine = create_engine(url)
    with engine.connect() as conn:
        conn.execute(text("DROP TABLE IF EXISTS attendance CASCADE"))
        conn.execute(text("DROP TABLE IF EXISTS users CASCADE"))
        conn.commit()
    Base.metadata.create_all(engine)
    factory = sessionmaker(bind=engine, expire_on_commit=False)
    db = factory()
    yield db
    db.close()
    with engine.connect() as conn:
        conn.execute(text("DROP TABLE IF EXISTS attendance CASCADE"))
        conn.execute(text("DROP TABLE IF EXISTS users CASCADE"))
        conn.commit()
    engine.dispose()


def _make_user(session, username: str, name: str, role: str = "intern") -> User:
    user = User(name=name, corpus_username=username, role=role)
    session.add(user)
    session.flush()
    return user


class TestScanLogin:
    def test_first_login_creates_attendance_record(self, session):
        intern = _make_user(session, "alice", "Alice")
        mentor = _make_user(session, "mentor1", "Mentor", role="mentor")

        record = scan_login(session, mentor, "alice")

        assert record.user_id == intern.id
        assert record.date == date.today()
        assert record.login_time is not None
        assert record.logout_time is None
        assert record.created_by == mentor.id

    def test_second_login_same_day_updates_existing(self, session):
        intern = _make_user(session, "bob", "Bob")
        mentor = _make_user(session, "mentor1", "Mentor", role="mentor")

        scan_login(session, mentor, "bob")
        with pytest.raises(AppError, match="already logged in today"):
            scan_login(session, mentor, "bob")

    def test_login_nonexistent_user_raises_not_found(self, session):
        mentor = _make_user(session, "mentor1", "Mentor", role="mentor")

        with pytest.raises(NotFoundError, match="not found"):
            scan_login(session, mentor, "nonexistent")


class TestScanLogout:
    def test_logout_without_prior_login_raises_error(self, session):
        intern = _make_user(session, "alice", "Alice")
        mentor = _make_user(session, "mentor1", "Mentor", role="mentor")

        with pytest.raises(AppError, match="has not logged in today"):
            scan_logout(session, mentor, "alice")

    def test_login_then_logout_creates_full_record(self, session):
        intern = _make_user(session, "bob", "Bob")
        mentor = _make_user(session, "mentor1", "Mentor", role="mentor")

        scan_login(session, mentor, "bob")
        record = scan_logout(session, mentor, "bob")

        assert record.login_time is not None
        assert record.logout_time is not None
        assert record.logout_time > record.login_time

    def test_double_logout_raises_error(self, session):
        intern = _make_user(session, "charlie", "Charlie")
        mentor = _make_user(session, "mentor1", "Mentor", role="mentor")

        scan_login(session, mentor, "charlie")
        scan_logout(session, mentor, "charlie")
        with pytest.raises(AppError, match="already logged out today"):
            scan_logout(session, mentor, "charlie")

    def test_logout_nonexistent_user_raises_not_found(self, session):
        mentor = _make_user(session, "mentor1", "Mentor", role="mentor")

        with pytest.raises(NotFoundError, match="not found"):
            scan_logout(session, mentor, "nonexistent")


class TestGetAttendance:
    def test_get_attendance_for_user(self, session):
        intern = _make_user(session, "alice", "Alice")
        mentor = _make_user(session, "mentor1", "Mentor", role="mentor")

        scan_login(session, mentor, "alice")
        records = get_attendance_for_user(session, intern.id)

        assert len(records) == 1
        assert records[0].user_id == intern.id

    def test_get_attendance_for_user_empty(self, session):
        intern = _make_user(session, "alice", "Alice")
        records = get_attendance_for_user(session, intern.id)
        assert records == []

    def test_get_attendance_for_date(self, session):
        intern = _make_user(session, "alice", "Alice")
        mentor = _make_user(session, "mentor1", "Mentor", role="mentor")

        scan_login(session, mentor, "alice")
        records = get_attendance_for_date(session, date.today())

        assert len(records) == 1
        assert records[0].user_id == intern.id

    def test_get_attendance_for_date_empty(self, session):
        records = get_attendance_for_date(session, date.today())
        assert records == []

    def test_multiple_users_on_same_date(self, session):
        alice = _make_user(session, "alice", "Alice")
        bob = _make_user(session, "bob", "Bob")
        mentor = _make_user(session, "mentor1", "Mentor", role="mentor")

        scan_login(session, mentor, "alice")
        scan_login(session, mentor, "bob")

        records = get_attendance_for_date(session, date.today())
        assert len(records) == 2
