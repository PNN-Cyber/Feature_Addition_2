import os
from datetime import datetime
from unittest.mock import patch

import pytest
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

from internship_activity_tracker.application.attendance_service import (
    check_in,
    check_out,
    lunch_end,
    lunch_start,
    scan,
)
from internship_activity_tracker.application.exceptions import AppError, ConflictError
from internship_activity_tracker.infrastructure.database import Base
from internship_activity_tracker.infrastructure.models import User

pytestmark = pytest.mark.usefixtures("session")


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


@pytest.fixture()
def admin(session):
    user = User(name="Admin User", corpus_username="admin", role="admin")
    session.add(user)
    session.flush()
    return user


@pytest.fixture()
def intern(session):
    user = User(name="Intern User", corpus_username="intern", role="intern")
    session.add(user)
    session.flush()
    return user


class TestAttendanceSequencing:
    def test_successful_full_day_flow(self, session, admin, intern):
        # 1. Login at 09:15
        with patch("internship_activity_tracker.application.attendance_service.datetime") as mock_dt:
            mock_dt.now.return_value = datetime(2026, 6, 28, 9, 15, 0)
            res = check_in(session, admin, intern.id)
            assert res["status"] == "ok"
            assert res["record"]["login_time"] == "2026-06-28T09:15:00"

        # 2. Start lunch at 13:00
        with patch("internship_activity_tracker.application.attendance_service.datetime") as mock_dt:
            mock_dt.now.return_value = datetime(2026, 6, 28, 13, 0, 0)
            res = lunch_start(session, admin, intern.id)
            assert res["status"] == "ok"
            assert res["record"]["lunch_start_time"] == "2026-06-28T13:00:00"

        # 3. End lunch at 13:45
        with patch("internship_activity_tracker.application.attendance_service.datetime") as mock_dt:
            mock_dt.now.return_value = datetime(2026, 6, 28, 13, 45, 0)
            res = lunch_end(session, admin, intern.id)
            assert res["status"] == "ok"
            assert res["record"]["lunch_end_time"] == "2026-06-28T13:45:00"

        # 4. Logout at 17:30
        with patch("internship_activity_tracker.application.attendance_service.datetime") as mock_dt:
            mock_dt.now.return_value = datetime(2026, 6, 28, 17, 30, 0)
            res = check_out(session, admin, intern.id)
            assert res["status"] == "ok"
            assert res["record"]["logout_time"] == "2026-06-28T17:30:00"
            # Net working duration: (17:30 - 09:15) - (13:45 - 13:00) = 8h 15m - 45m = 7h 30m
            assert res["record"]["net_work_duration"] == "07:30"

    def test_successful_no_lunch_flow(self, session, admin, intern):
        # 1. Login at 09:15
        with patch("internship_activity_tracker.application.attendance_service.datetime") as mock_dt:
            mock_dt.now.return_value = datetime(2026, 6, 28, 9, 15, 0)
            check_in(session, admin, intern.id)

        # 2. Logout at 17:30 (no lunch break recorded)
        with patch("internship_activity_tracker.application.attendance_service.datetime") as mock_dt:
            mock_dt.now.return_value = datetime(2026, 6, 28, 17, 30, 0)
            res = check_out(session, admin, intern.id)
            assert res["status"] == "ok"
            assert res["record"]["lunch_start_time"] == ""
            assert res["record"]["lunch_end_time"] == ""
            # Net working duration: 17:30 - 09:15 = 8h 15m
            assert res["record"]["net_work_duration"] == "08:15"

    def test_validation_lunch_start_before_login(self, session, admin, intern):
        # Try lunch start without login
        with pytest.raises(ConflictError, match="has not checked in today"):
            lunch_start(session, admin, intern.id)

        # Login at 09:15
        with patch("internship_activity_tracker.application.attendance_service.datetime") as mock_dt:
            mock_dt.now.return_value = datetime(2026, 6, 28, 9, 15, 0)
            check_in(session, admin, intern.id)

        # Try lunch start before check-in time (e.g. 09:00)
        with patch("internship_activity_tracker.application.attendance_service.datetime") as mock_dt:
            mock_dt.now.return_value = datetime(2026, 6, 28, 9, 0, 0)
            with pytest.raises(ConflictError, match="Lunch must start after check-in"):
                lunch_start(session, admin, intern.id)

    def test_validation_lunch_start_after_logout(self, session, admin, intern):
        # Login at 09:15
        with patch("internship_activity_tracker.application.attendance_service.datetime") as mock_dt:
            mock_dt.now.return_value = datetime(2026, 6, 28, 9, 15, 0)
            check_in(session, admin, intern.id)

        # Logout at 17:30
        with patch("internship_activity_tracker.application.attendance_service.datetime") as mock_dt:
            mock_dt.now.return_value = datetime(2026, 6, 28, 17, 30, 0)
            check_out(session, admin, intern.id)

        # Try lunch start at 18:00
        with patch("internship_activity_tracker.application.attendance_service.datetime") as mock_dt:
            mock_dt.now.return_value = datetime(2026, 6, 28, 18, 0, 0)
            with pytest.raises(ConflictError, match="Cannot start lunch after check-out"):
                lunch_start(session, admin, intern.id)

    def test_validation_lunch_end_before_lunch_start(self, session, admin, intern):
        # Login at 09:15
        with patch("internship_activity_tracker.application.attendance_service.datetime") as mock_dt:
            mock_dt.now.return_value = datetime(2026, 6, 28, 9, 15, 0)
            check_in(session, admin, intern.id)

        # Try lunch end without starting lunch
        with pytest.raises(ConflictError, match="Lunch has not started"):
            lunch_end(session, admin, intern.id)

        # Start lunch at 13:00
        with patch("internship_activity_tracker.application.attendance_service.datetime") as mock_dt:
            mock_dt.now.return_value = datetime(2026, 6, 28, 13, 0, 0)
            lunch_start(session, admin, intern.id)

        # Try lunch end before lunch start (e.g. 12:45)
        with patch("internship_activity_tracker.application.attendance_service.datetime") as mock_dt:
            mock_dt.now.return_value = datetime(2026, 6, 28, 12, 45, 0)
            with pytest.raises(ConflictError, match="Lunch end must be after lunch start"):
                lunch_end(session, admin, intern.id)

    def test_validation_lunch_end_after_logout(self, session, admin, intern):
        # Login at 09:15
        with patch("internship_activity_tracker.application.attendance_service.datetime") as mock_dt:
            mock_dt.now.return_value = datetime(2026, 6, 28, 9, 15, 0)
            check_in(session, admin, intern.id)

        # Start lunch at 13:00
        with patch("internship_activity_tracker.application.attendance_service.datetime") as mock_dt:
            mock_dt.now.return_value = datetime(2026, 6, 28, 13, 0, 0)
            lunch_start(session, admin, intern.id)

        # Logout at 17:30 (incomplete lunch break)
        with patch("internship_activity_tracker.application.attendance_service.datetime") as mock_dt:
            mock_dt.now.return_value = datetime(2026, 6, 28, 17, 30, 0)
            check_out(session, admin, intern.id)

        # Try lunch end at 18:00
        with patch("internship_activity_tracker.application.attendance_service.datetime") as mock_dt:
            mock_dt.now.return_value = datetime(2026, 6, 28, 18, 0, 0)
            with pytest.raises(ConflictError, match="Cannot end lunch after check-out"):
                lunch_end(session, admin, intern.id)

    def test_validation_logout_before_lunch_start_or_end(self, session, admin, intern):
        # Login at 09:15
        with patch("internship_activity_tracker.application.attendance_service.datetime") as mock_dt:
            mock_dt.now.return_value = datetime(2026, 6, 28, 9, 15, 0)
            check_in(session, admin, intern.id)

        # Start lunch at 13:00
        with patch("internship_activity_tracker.application.attendance_service.datetime") as mock_dt:
            mock_dt.now.return_value = datetime(2026, 6, 28, 13, 0, 0)
            lunch_start(session, admin, intern.id)

        # Try to logout before ending lunch, at 12:45
        with patch("internship_activity_tracker.application.attendance_service.datetime") as mock_dt:
            mock_dt.now.return_value = datetime(2026, 6, 28, 12, 45, 0)
            with pytest.raises(ConflictError, match="Check-out must be after lunch start"):
                check_out(session, admin, intern.id)

        # End lunch at 13:45
        with patch("internship_activity_tracker.application.attendance_service.datetime") as mock_dt:
            mock_dt.now.return_value = datetime(2026, 6, 28, 13, 45, 0)
            lunch_end(session, admin, intern.id)

        # Try to logout before lunch end time (e.g. 13:30)
        with patch("internship_activity_tracker.application.attendance_service.datetime") as mock_dt:
            mock_dt.now.return_value = datetime(2026, 6, 28, 13, 30, 0)
            with pytest.raises(ConflictError, match="Check-out must be after lunch end"):
                check_out(session, admin, intern.id)


class TestAttendanceScanRouting:
    def test_scan_routing_success(self, session, admin, intern):
        # login
        with patch("internship_activity_tracker.application.attendance_service.datetime") as mock_dt:
            mock_dt.now.return_value = datetime(2026, 6, 28, 9, 15, 0)
            res = scan(session, admin, intern.id, "login")
            assert res["status"] == "ok"
            assert res["record"]["login_time"] == "2026-06-28T09:15:00"

        # lunch_start
        with patch("internship_activity_tracker.application.attendance_service.datetime") as mock_dt:
            mock_dt.now.return_value = datetime(2026, 6, 28, 13, 0, 0)
            res = scan(session, admin, intern.id, "lunch_start")
            assert res["status"] == "ok"
            assert res["record"]["lunch_start_time"] == "2026-06-28T13:00:00"

        # lunch_end
        with patch("internship_activity_tracker.application.attendance_service.datetime") as mock_dt:
            mock_dt.now.return_value = datetime(2026, 6, 28, 13, 45, 0)
            res = scan(session, admin, intern.id, "lunch_end")
            assert res["status"] == "ok"
            assert res["record"]["lunch_end_time"] == "2026-06-28T13:45:00"

        # logout
        with patch("internship_activity_tracker.application.attendance_service.datetime") as mock_dt:
            mock_dt.now.return_value = datetime(2026, 6, 28, 17, 30, 0)
            res = scan(session, admin, intern.id, "logout")
            assert res["status"] == "ok"
            assert res["record"]["logout_time"] == "2026-06-28T17:30:00"
            assert res["record"]["net_work_duration"] == "07:30"

    def test_scan_routing_invalid_event_type(self, session, admin, intern):
        with pytest.raises(AppError, match="Invalid event type"):
            scan(session, admin, intern.id, "invalid_type")
