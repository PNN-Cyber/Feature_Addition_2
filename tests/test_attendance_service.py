import os

import pytest
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

from internship_activity_tracker.application.attendance_service import record_scan
from internship_activity_tracker.application.exceptions import (
    ConflictError,
    ForbiddenError,
    NotFoundError,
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


def _make_user(session, *, corpus_username: str, role: str = "intern") -> User:
    user = User(
        name=corpus_username,
        corpus_username=corpus_username,
        role=role,
    )
    session.add(user)
    session.commit()
    return user


def test_login_then_logout_succeeds(session):
    mentor = _make_user(session, corpus_username="mentor1", role="mentor")
    intern = _make_user(session, corpus_username="intern1", role="intern")

    login_result = record_scan(session, mentor, intern.corpus_username, "login")
    assert login_result["event_type"] == "login"
    assert login_result["login_time"] is not None
    assert login_result["logout_time"] is None

    logout_result = record_scan(session, mentor, intern.corpus_username, "logout")
    assert logout_result["event_type"] == "logout"
    assert logout_result["logout_time"] is not None


def test_logout_without_prior_login_rejected(session):
    mentor = _make_user(session, corpus_username="mentor2", role="mentor")
    intern = _make_user(session, corpus_username="intern2", role="intern")

    with pytest.raises(ConflictError):
        record_scan(session, mentor, intern.corpus_username, "logout")


def test_duplicate_login_without_logout_rejected(session):
    mentor = _make_user(session, corpus_username="mentor3", role="mentor")
    intern = _make_user(session, corpus_username="intern3", role="intern")

    record_scan(session, mentor, intern.corpus_username, "login")
    with pytest.raises(ConflictError):
        record_scan(session, mentor, intern.corpus_username, "login")


def test_second_login_after_logout_succeeds(session):
    mentor = _make_user(session, corpus_username="mentor4", role="mentor")
    intern = _make_user(session, corpus_username="intern4", role="intern")

    record_scan(session, mentor, intern.corpus_username, "login")
    record_scan(session, mentor, intern.corpus_username, "logout")
    second_login = record_scan(session, mentor, intern.corpus_username, "login")
    assert second_login["event_type"] == "login"


def test_intern_cannot_self_scan(session):
    intern = _make_user(session, corpus_username="intern5", role="intern")

    with pytest.raises(ForbiddenError):
        record_scan(session, intern, intern.corpus_username, "login")


def test_unknown_qr_payload_rejected(session):
    mentor = _make_user(session, corpus_username="mentor6", role="mentor")

    with pytest.raises(NotFoundError):
        record_scan(session, mentor, "does-not-exist", "login")
