from __future__ import annotations

import os
from datetime import date
from decimal import Decimal

import pytest
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

from internship_activity_tracker.application.exceptions import AppError, ConflictError, ForbiddenError
from internship_activity_tracker.application.worklog_service import (
    approve_worklog,
    create_worklog,
    delete_worklog,
    list_worklogs,
    update_worklog,
)
from internship_activity_tracker.infrastructure.database import Base
from internship_activity_tracker.infrastructure.models import User, WorkLog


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


# ── helpers ──


def _make_user(session, name, role, **kw):
    u = User(name=name, corpus_username=name.lower(), role=role, **kw)
    session.add(u)
    session.flush()
    return u


# ── tests ──


class TestWorkLogService:
    def test_intern_creates_worklog(self, session):
        intern = _make_user(session, "Intern", "intern")
        log_date = date(2026, 7, 6)
        summary = "Worked on Alembic migration and services"
        hours = Decimal("6.50")

        res = create_worklog(session, intern, log_date=log_date, summary=summary, hours_spent=hours)

        assert res["user_id"] == intern.id
        assert res["log_date"] == "2026-07-06"
        assert res["summary"] == summary
        assert res["hours_spent"] == 6.5
        assert res["status"] == "draft"

    def test_create_duplicate_raises_conflict(self, session):
        intern = _make_user(session, "Intern", "intern")
        log_date = date(2026, 7, 6)

        create_worklog(session, intern, log_date=log_date, summary="Task A")

        with pytest.raises(ConflictError, match="already exists for this date"):
            create_worklog(session, intern, log_date=log_date, summary="Task B")

    def test_non_intern_cannot_create_raises_forbidden(self, session):
        mentor = _make_user(session, "Mentor", "mentor")
        log_date = date(2026, 7, 6)

        with pytest.raises(ForbiddenError, match="Only interns can"):
            create_worklog(session, mentor, log_date=log_date, summary="Task")

    def test_list_my_worklogs(self, session):
        intern1 = _make_user(session, "Intern1", "intern")
        intern2 = _make_user(session, "Intern2", "intern")

        create_worklog(session, intern1, log_date=date(2026, 7, 5), summary="Task 1")
        create_worklog(session, intern1, log_date=date(2026, 7, 6), summary="Task 2")
        create_worklog(session, intern2, log_date=date(2026, 7, 6), summary="Task 3")

        logs = list_worklogs(session, intern1)
        assert len(logs) == 2
        # sorted desc by date
        assert logs[0]["log_date"] == "2026-07-06"
        assert logs[1]["log_date"] == "2026-07-05"

    def test_update_worklog_draft(self, session):
        intern = _make_user(session, "Intern", "intern")
        log = create_worklog(session, intern, log_date=date(2026, 7, 6), summary="Draft task")

        updated = update_worklog(session, intern, log["id"], summary="Updated task", hours_spent=Decimal("4.00"))
        assert updated["summary"] == "Updated task"
        assert updated["hours_spent"] == 4.0

    def test_update_non_draft_raises_forbidden(self, session):
        intern = _make_user(session, "Intern", "intern")
        log = create_worklog(session, intern, log_date=date(2026, 7, 6), summary="Draft task")

        # simulate changing status to non-draft in db
        db_log = session.get(WorkLog, log["id"])
        db_log.status = "approved"
        session.commit()

        with pytest.raises(ForbiddenError, match="Only draft worklogs can be edited"):
            update_worklog(session, intern, log["id"], summary="Updated task")

    def test_update_other_user_worklog_raises_forbidden(self, session):
        intern1 = _make_user(session, "Intern1", "intern")
        intern2 = _make_user(session, "Intern2", "intern")
        log = create_worklog(session, intern1, log_date=date(2026, 7, 6), summary="Draft task")

        with pytest.raises(ForbiddenError, match="You cannot modify another user's worklog"):
            update_worklog(session, intern2, log["id"], summary="Hack attempt")

    def test_delete_worklog_draft(self, session):
        intern = _make_user(session, "Intern", "intern")
        log = create_worklog(session, intern, log_date=date(2026, 7, 6), summary="Draft task")

        delete_worklog(session, intern, log["id"])
        assert len(list_worklogs(session, intern)) == 0

    def test_delete_non_draft_raises_forbidden(self, session):
        intern = _make_user(session, "Intern", "intern")
        log = create_worklog(session, intern, log_date=date(2026, 7, 6), summary="Draft task")

        db_log = session.get(WorkLog, log["id"])
        db_log.status = "approved"
        session.commit()

        with pytest.raises(ForbiddenError, match="Only draft worklogs can be deleted"):
            delete_worklog(session, intern, log["id"])

    def test_self_approve_worklog_success(self, session):
        intern = _make_user(session, "Intern", "intern")
        log = create_worklog(session, intern, log_date=date(2026, 7, 6), summary="Task to approve")

        res = approve_worklog(session, intern, log["id"])
        assert res["status"] == "self_approved"
        assert res["self_approved_at"] is not None

        # Verify read-only: updates are blocked
        with pytest.raises(ForbiddenError, match="Only draft worklogs can be edited"):
            update_worklog(session, intern, log["id"], summary="Try edit")

        # Verify read-only: deletes are blocked
        with pytest.raises(ForbiddenError, match="Only draft worklogs can be deleted"):
            delete_worklog(session, intern, log["id"])

    def test_self_approve_already_approved_raises_conflict(self, session):
        intern = _make_user(session, "Intern", "intern")
        log = create_worklog(session, intern, log_date=date(2026, 7, 6), summary="Task to approve")

        approve_worklog(session, intern, log["id"])

        with pytest.raises(ConflictError, match="already self-approved"):
            approve_worklog(session, intern, log["id"])

    def test_self_approve_future_date_raises_bad_request(self, session):
        from datetime import timedelta

        intern = _make_user(session, "Intern", "intern")
        future_date = date.today() + timedelta(days=1)
        log = create_worklog(session, intern, log_date=future_date, summary="Future task")

        with pytest.raises(AppError, match="Cannot self-approve a worklog for a future date"):
            approve_worklog(session, intern, log["id"])

    def test_self_approve_other_user_worklog_raises_forbidden(self, session):
        intern1 = _make_user(session, "Intern1", "intern")
        intern2 = _make_user(session, "Intern2", "intern")
        log = create_worklog(session, intern1, log_date=date(2026, 7, 6), summary="Task to approve")

        with pytest.raises(ForbiddenError, match="You cannot modify another user's worklog"):
            approve_worklog(session, intern2, log["id"])
