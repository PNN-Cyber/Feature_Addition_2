import os
from datetime import date
from unittest.mock import patch

import pytest
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

from internship_activity_tracker.application import user_service, worklog_faculty_approval_service
from internship_activity_tracker.application.exceptions import ConflictError, ForbiddenError, NotFoundError
from internship_activity_tracker.infrastructure.database import Base
from internship_activity_tracker.infrastructure.models import User, WorklogFacultyApproval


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


def _make_user(session, name="User", username="user1", role="intern"):
    u = User(name=name, corpus_username=username, role=role)
    session.add(u)
    session.flush()
    return u


# ── assign_faculty ────────────────────────────────────────────────────────────


def test_assign_faculty_success(session):
    admin = _make_user(session, "Admin", "admin", role="admin")
    faculty = _make_user(session, "Faculty", "faculty1", role="faculty")
    intern = _make_user(session, "Intern", "intern1", role="intern")

    result = user_service.assign_faculty(session, admin, intern.id, faculty.id)

    assert result["faculty_id"] == faculty.id
    session.refresh(intern)
    assert intern.faculty_id == faculty.id


def test_assign_faculty_rejects_non_admin(session):
    mentor = _make_user(session, "Mentor", "mentor1", role="mentor")
    faculty = _make_user(session, "Faculty", "faculty1", role="faculty")
    intern = _make_user(session, "Intern", "intern1", role="intern")

    with pytest.raises(ForbiddenError):
        user_service.assign_faculty(session, mentor, intern.id, faculty.id)


def test_assign_faculty_rejects_invalid_intern_role(session):
    admin = _make_user(session, "Admin", "admin", role="admin")
    faculty = _make_user(session, "Faculty", "faculty1", role="faculty")
    mentor = _make_user(session, "Mentor", "mentor1", role="mentor")

    with pytest.raises(ConflictError):
        user_service.assign_faculty(session, admin, mentor.id, faculty.id)


def test_assign_faculty_rejects_invalid_faculty_role(session):
    admin = _make_user(session, "Admin", "admin", role="admin")
    intern = _make_user(session, "Intern", "intern1", role="intern")
    mentor = _make_user(session, "Mentor", "mentor1", role="mentor")

    with pytest.raises(ConflictError):
        user_service.assign_faculty(session, admin, intern.id, mentor.id)


def test_assign_faculty_rejects_missing_intern(session):
    admin = _make_user(session, "Admin", "admin", role="admin")
    faculty = _make_user(session, "Faculty", "faculty1", role="faculty")

    with pytest.raises(NotFoundError):
        user_service.assign_faculty(session, admin, 99999, faculty.id)


def test_assign_faculty_rejects_missing_faculty(session):
    admin = _make_user(session, "Admin", "admin", role="admin")
    intern = _make_user(session, "Intern", "intern1", role="intern")

    with pytest.raises(NotFoundError):
        user_service.assign_faculty(session, admin, intern.id, 99999)


# ── reassign_faculty ──────────────────────────────────────────────────────────


def test_reassign_faculty_overwrites_existing(session):
    admin = _make_user(session, "Admin", "admin", role="admin")
    faculty1 = _make_user(session, "Faculty1", "faculty1", role="faculty")
    faculty2 = _make_user(session, "Faculty2", "faculty2", role="faculty")
    intern = _make_user(session, "Intern", "intern1", role="intern")

    user_service.assign_faculty(session, admin, intern.id, faculty1.id)
    result = user_service.reassign_faculty(session, admin, intern.id, faculty2.id)

    assert result["faculty_id"] == faculty2.id
    session.refresh(intern)
    assert intern.faculty_id == faculty2.id


# ── list_assigned_interns ─────────────────────────────────────────────────────


def test_list_assigned_interns_returns_matching(session):
    admin = _make_user(session, "Admin", "admin", role="admin")
    faculty = _make_user(session, "Faculty", "faculty1", role="faculty")
    intern1 = _make_user(session, "Intern1", "intern1", role="intern")
    intern2 = _make_user(session, "Intern2", "intern2", role="intern")

    user_service.assign_faculty(session, admin, intern1.id, faculty.id)
    user_service.assign_faculty(session, admin, intern2.id, faculty.id)

    result = user_service.list_assigned_interns(session, faculty)

    assert len(result) == 2
    assert {r["id"] for r in result} == {intern1.id, intern2.id}


def test_list_assigned_interns_excludes_non_intern_roles(session):
    admin = _make_user(session, "Admin", "admin", role="admin")
    faculty = _make_user(session, "Faculty", "faculty1", role="faculty")
    _make_user(session, "Mentor", "mentor1", role="mentor")
    intern = _make_user(session, "Intern", "intern1", role="intern")

    user_service.assign_faculty(session, admin, intern.id, faculty.id)

    result = user_service.list_assigned_interns(session, faculty)

    assert all(r["role"] == "intern" for r in result)


def test_list_assigned_interns_forbids_non_faculty(session):
    admin = _make_user(session, "Admin", "admin", role="admin")

    with pytest.raises(ForbiddenError):
        user_service.list_assigned_interns(session, admin)


def test_list_assigned_interns_empty_when_no_assignments(session):
    faculty = _make_user(session, "Faculty", "faculty1", role="faculty")

    result = user_service.list_assigned_interns(session, faculty)

    assert result == []


# ── worklog faculty approval ──────────────────────────────────────────────────


def test_approve_week_success(session):
    admin = _make_user(session, "Admin", "admin", role="admin")
    faculty = _make_user(session, "Faculty", "faculty1", role="faculty")
    intern = _make_user(session, "Intern", "intern1", role="intern")
    user_service.assign_faculty(session, admin, intern.id, faculty.id)
    week = date(2026, 6, 1)

    result = worklog_faculty_approval_service.approve_week(session, faculty, intern.id, week)

    assert result["status"] == "approved"
    assert result["user_id"] == intern.id
    assert result["approved_by"] == faculty.id


def test_reject_week_success(session):
    admin = _make_user(session, "Admin", "admin", role="admin")
    faculty = _make_user(session, "Faculty", "faculty1", role="faculty")
    intern = _make_user(session, "Intern", "intern1", role="intern")
    user_service.assign_faculty(session, admin, intern.id, faculty.id)
    week = date(2026, 6, 1)

    result = worklog_faculty_approval_service.reject_week(session, faculty, intern.id, week, "Missing worklogs")

    assert result["status"] == "rejected"
    assert result["comments"] == "Missing worklogs"
    assert result["approved_by"] == faculty.id


def test_non_faculty_cannot_approve(session):
    admin = _make_user(session, "Admin", "admin", role="admin")
    intern = _make_user(session, "Intern", "intern1", role="intern")

    with pytest.raises(ForbiddenError):
        worklog_faculty_approval_service.approve_week(session, admin, intern.id, date(2026, 6, 1))


def test_wrong_faculty_assignment_blocked(session):
    admin = _make_user(session, "Admin", "admin", role="admin")
    faculty1 = _make_user(session, "Faculty1", "faculty1", role="faculty")
    faculty2 = _make_user(session, "Faculty2", "faculty2", role="faculty")
    intern = _make_user(session, "Intern", "intern1", role="intern")
    user_service.assign_faculty(session, admin, intern.id, faculty1.id)

    with pytest.raises(ForbiddenError):
        worklog_faculty_approval_service.approve_week(session, faculty2, intern.id, date(2026, 6, 1))


def test_missing_self_approval_blocks(session):
    admin = _make_user(session, "Admin", "admin", role="admin")
    faculty = _make_user(session, "Faculty", "faculty1", role="faculty")
    intern = _make_user(session, "Intern", "intern1", role="intern")
    user_service.assign_faculty(session, admin, intern.id, faculty.id)

    with patch(
        "internship_activity_tracker.application.worklog_faculty_approval_service._is_week_ready_for_faculty_approval",
        return_value=False,
    ):
        with pytest.raises(ConflictError):
            worklog_faculty_approval_service.approve_week(session, faculty, intern.id, date(2026, 6, 1))


# ── list_pending_weeks ──────────────────────────────────────────────────────


def test_list_pending_weeks_returns_matching(session):
    admin = _make_user(session, "Admin", "admin", role="admin")
    faculty = _make_user(session, "Faculty", "faculty1", role="faculty")
    intern = _make_user(session, "Intern", "intern1", role="intern")
    user_service.assign_faculty(session, admin, intern.id, faculty.id)
    worklog_faculty_approval_service.approve_week(session, faculty, intern.id, date(2026, 6, 1))
    worklog_faculty_approval_service.reject_week(session, faculty, intern.id, date(2026, 6, 8), "late")
    pending_week = date(2026, 6, 15)
    approval = WorklogFacultyApproval(user_id=intern.id, week_start_date=pending_week, status="pending")
    session.add(approval)
    session.flush()

    result = worklog_faculty_approval_service.list_pending_weeks(session, faculty)

    assert len(result) == 1
    assert result[0]["week_start_date"] == pending_week.isoformat()


def test_list_pending_weeks_empty_when_no_pending(session):
    faculty = _make_user(session, "Faculty", "faculty1", role="faculty")
    result = worklog_faculty_approval_service.list_pending_weeks(session, faculty)
    assert result == []


def test_list_pending_weeks_forbids_non_faculty(session):
    admin = _make_user(session, "Admin", "admin", role="admin")
    with pytest.raises(ForbiddenError):
        worklog_faculty_approval_service.list_pending_weeks(session, admin)


# ── duplicate prevention ─────────────────────────────────────────────────────


def test_approve_week_blocks_duplicate(session):
    admin = _make_user(session, "Admin", "admin", role="admin")
    faculty = _make_user(session, "Faculty", "faculty1", role="faculty")
    intern = _make_user(session, "Intern", "intern1", role="intern")
    user_service.assign_faculty(session, admin, intern.id, faculty.id)
    worklog_faculty_approval_service.approve_week(session, faculty, intern.id, date(2026, 6, 1))

    with pytest.raises(ConflictError):
        worklog_faculty_approval_service.approve_week(session, faculty, intern.id, date(2026, 6, 1))


def test_reject_week_blocks_duplicate(session):
    admin = _make_user(session, "Admin", "admin", role="admin")
    faculty = _make_user(session, "Faculty", "faculty1", role="faculty")
    intern = _make_user(session, "Intern", "intern1", role="intern")
    user_service.assign_faculty(session, admin, intern.id, faculty.id)
    worklog_faculty_approval_service.reject_week(session, faculty, intern.id, date(2026, 6, 1), "missing")

    with pytest.raises(ConflictError):
        worklog_faculty_approval_service.reject_week(session, faculty, intern.id, date(2026, 6, 1), "retry")


# ── future week blocking ─────────────────────────────────────────────────────


def test_approve_week_blocks_future_week(session):
    admin = _make_user(session, "Admin", "admin", role="admin")
    faculty = _make_user(session, "Faculty", "faculty1", role="faculty")
    intern = _make_user(session, "Intern", "intern1", role="intern")
    user_service.assign_faculty(session, admin, intern.id, faculty.id)

    with pytest.raises(ConflictError):
        worklog_faculty_approval_service.approve_week(session, faculty, intern.id, date(2099, 1, 1))


def test_reject_week_blocks_future_week(session):
    admin = _make_user(session, "Admin", "admin", role="admin")
    faculty = _make_user(session, "Faculty", "faculty1", role="faculty")
    intern = _make_user(session, "Intern", "intern1", role="intern")
    user_service.assign_faculty(session, admin, intern.id, faculty.id)

    with pytest.raises(ConflictError):
        worklog_faculty_approval_service.reject_week(session, faculty, intern.id, date(2099, 1, 1), "future")


# ── non-faculty rejection ───────────────────────────────────────────────────


def test_non_faculty_cannot_reject(session):
    admin = _make_user(session, "Admin", "admin", role="admin")
    intern = _make_user(session, "Intern", "intern1", role="intern")

    with pytest.raises(ForbiddenError):
        worklog_faculty_approval_service.reject_week(session, admin, intern.id, date(2026, 6, 1), "nope")


# ── wrong faculty for rejection ─────────────────────────────────────────────


def test_wrong_faculty_assignment_blocked_for_reject(session):
    admin = _make_user(session, "Admin", "admin", role="admin")
    faculty1 = _make_user(session, "Faculty1", "faculty1", role="faculty")
    faculty2 = _make_user(session, "Faculty2", "faculty2", role="faculty")
    intern = _make_user(session, "Intern", "intern1", role="intern")
    user_service.assign_faculty(session, admin, intern.id, faculty1.id)

    with pytest.raises(ForbiddenError):
        worklog_faculty_approval_service.reject_week(session, faculty2, intern.id, date(2026, 6, 1), "not yours")
