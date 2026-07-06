import os

import pytest
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

from internship_activity_tracker.application import user_service
from internship_activity_tracker.application.exceptions import ConflictError, ForbiddenError, NotFoundError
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
