from datetime import date
from unittest.mock import MagicMock, patch

import pytest
from sqlalchemy import select

from internship_activity_tracker.application.attendance_service import (
    get_attendance_for_date,
    get_attendance_for_user,
    scan_login,
    scan_logout,
)
from internship_activity_tracker.application.exceptions import AppError, NotFoundError
from internship_activity_tracker.infrastructure.models import Attendance, User


def _mock_user(corpus_username: str = "alice", name: str = "Alice", id: int = 1) -> User:
    user = MagicMock(spec=User)
    user.id = id
    user.corpus_username = corpus_username
    user.name = name
    return user


def _mock_attendance(user_id: int = 1, login=None, logout=None) -> MagicMock:
    att = MagicMock(spec=Attendance)
    att.id = 1
    att.user_id = user_id
    att.date = date.today()
    att.login_time = login
    att.logout_time = logout
    att.created_by = 2
    att.created_at = None
    att.updated_at = None
    return att


class TestScanLogin:
    def test_first_login_creates_attendance(self):
        session = MagicMock()
        session.scalar.side_effect = [
            _mock_user(),  # first scalar — find user
            None,  # second scalar — no existing attendance
        ]
        mentor = _mock_user("mentor", "Mentor", id=2)

        result = scan_login(session, mentor, "alice")

        assert result.user_id == 1
        assert result.login_time is not None
        assert result.logout_time is None
        assert result.created_by == 2
        session.add.assert_called_once()

    def test_second_login_raises_error(self):
        existing = _mock_attendance(login="2026-07-16 09:00:00")
        session = MagicMock()
        session.scalar.side_effect = [
            _mock_user(),  # find user
            existing,  # existing attendance with login_time set
        ]
        mentor = _mock_user("mentor", "Mentor", id=2)

        with pytest.raises(AppError, match="already logged in today"):
            scan_login(session, mentor, "alice")

    def test_login_nonexistent_user_raises_not_found(self):
        session = MagicMock()
        session.scalar.return_value = None  # user not found
        mentor = _mock_user("mentor", "Mentor", id=2)

        with pytest.raises(NotFoundError, match="not found"):
            scan_login(session, mentor, "nonexistent")


class TestScanLogout:
    def test_logout_without_login_raises_error(self):
        session = MagicMock()
        session.scalar.side_effect = [
            _mock_user(),  # find user
            None,  # no attendance record at all
        ]
        mentor = _mock_user("mentor", "Mentor", id=2)

        with pytest.raises(AppError, match="has not logged in today"):
            scan_logout(session, mentor, "alice")

    def test_login_then_logout_succeeds(self):
        existing = _mock_attendance(login="2026-07-16 09:00:00")
        session = MagicMock()
        session.scalar.side_effect = [
            _mock_user(),  # find user
            existing,  # existing attendance with login_time
        ]
        mentor = _mock_user("mentor", "Mentor", id=2)

        result = scan_logout(session, mentor, "alice")

        assert result.logout_time is not None
        assert result.login_time is not None

    def test_double_logout_raises_error(self):
        existing = _mock_attendance(login="2026-07-16 09:00:00", logout="2026-07-16 17:00:00")
        session = MagicMock()
        session.scalar.side_effect = [
            _mock_user(),  # find user
            existing,  # existing attendance with logout_time already set
        ]
        mentor = _mock_user("mentor", "Mentor", id=2)

        with pytest.raises(AppError, match="already logged out today"):
            scan_logout(session, mentor, "alice")

    def test_logout_nonexistent_user_raises_not_found(self):
        session = MagicMock()
        session.scalar.return_value = None  # user not found
        mentor = _mock_user("mentor", "Mentor", id=2)

        with pytest.raises(NotFoundError, match="not found"):
            scan_logout(session, mentor, "nonexistent")


class TestGetAttendance:
    def _mock_scalars(self, items: list):
        result = MagicMock()
        result.__iter__.return_value = iter(items)
        return result

    def test_get_attendance_by_user(self):
        session = MagicMock()
        session.scalars.return_value = self._mock_scalars([_mock_attendance()])

        result = get_attendance_for_user(session, 1)

        assert len(result) == 1
        assert result[0].user_id == 1

    def test_get_attendance_by_user_empty(self):
        session = MagicMock()
        session.scalars.return_value = self._mock_scalars([])

        result = get_attendance_for_user(session, 1)

        assert result == []

    def test_get_attendance_by_date(self):
        session = MagicMock()
        session.scalars.return_value = self._mock_scalars([_mock_attendance()])

        result = get_attendance_for_date(session, date.today())

        assert len(result) == 1

    def test_get_attendance_by_date_empty(self):
        session = MagicMock()
        session.scalars.return_value = self._mock_scalars([])

        result = get_attendance_for_date(session, date.today())

        assert result == []

    def test_multiple_users_same_date(self):
        session = MagicMock()
        session.scalars.return_value = self._mock_scalars([
            _mock_attendance(user_id=1),
            _mock_attendance(user_id=2),
        ])

        result = get_attendance_for_date(session, date.today())

        assert len(result) == 2
