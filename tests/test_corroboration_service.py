from __future__ import annotations

import os
from datetime import date, datetime
from decimal import Decimal
from unittest.mock import patch

import pytest
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

from internship_activity_tracker.application.corroboration_service import (
    get_active_flags_for_user,
    resolve_corroboration_flag,
    run_worklog_activity_mismatch_check,
)
from internship_activity_tracker.application.exceptions import ForbiddenError
from internship_activity_tracker.infrastructure.database import Base
from internship_activity_tracker.infrastructure.models import CorroborationFlag, User, WorkLog
from internship_activity_tracker.services.weekly_performance.models import WeeklyActivity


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


def _make_user(session, name: str, role: str, **kw) -> User:
    user = User(name=name, corpus_username=name.lower(), role=role, **kw)
    session.add(user)
    session.flush()
    return user


def _make_worklog(session, user: User, log_date: date, summary: str, hours: Decimal, status: str = "approved") -> WorkLog:
    worklog = WorkLog(
        user_id=user.id,
        log_date=log_date,
        summary=summary,
        hours_spent=hours,
        status=status,
        created_at=datetime.utcnow(),
        updated_at=datetime.utcnow(),
    )
    session.add(worklog)
    session.flush()
    return worklog


class TestCorroborationService:

    @patch("internship_activity_tracker.application.corroboration_service.aggregate_intern_data")
    def test_draft_worklog_not_checked(self, mock_aggregate, session):
        intern = _make_user(session, "Intern1", "intern", gitlab_username="intern1")
        _make_worklog(session, intern, date(2026, 7, 6), "Too short", Decimal("1.00"), status="draft")

        flags = run_worklog_activity_mismatch_check(session, intern.id, None)
        assert len(flags) == 0
        assert mock_aggregate.call_count == 0

    @patch("internship_activity_tracker.application.corroboration_service.aggregate_intern_data")
    def test_vague_summary_writes_effectively(self, mock_aggregate, session):
        intern = _make_user(session, "Intern1", "intern", gitlab_username="intern1")
        _make_worklog(session, intern, date(2026, 7, 6), "Short summary", Decimal("1.00"), status="approved")

        # Mock activity return
        fake_activity = WeeklyActivity(intern_name="Intern1", gitlab_username="intern1", corpus_uid="intern1")
        # No gitlab data for date
        fake_activity.daily_data = {"2026-07-06": {"gitlab": {"mrs": 0, "issues": 0, "commits": 0}, "corpus": {"audio_urls": []}}}
        mock_aggregate.return_value = fake_activity

        flags = run_worklog_activity_mismatch_check(session, intern.id, None)
        assert len(flags) == 1
        assert flags[0]["related_parameter_key"] == "writes_effectively"
        assert "too short/vague" in flags[0]["details"]

    @patch("internship_activity_tracker.application.corroboration_service.aggregate_intern_data")
    def test_significant_hours_no_act_performs_dependably(self, mock_aggregate, session):
        intern = _make_user(session, "Intern1", "intern", gitlab_username="intern1")
        # Log 4 hours for technical-sounding task, but summary is long enough (>20 chars)
        _make_worklog(
            session,
            intern,
            date(2026, 7, 6),
            "Working on implementing complex features and solving bugs in app router.",
            Decimal("4.50"),
            status="approved",
        )

        # Mock activity return with 0 commits/MRs/issues
        fake_activity = WeeklyActivity(intern_name="Intern1", gitlab_username="intern1", corpus_uid="intern1")
        fake_activity.daily_data = {"2026-07-06": {"gitlab": {"mrs": 0, "issues": 0, "commits": 0}, "corpus": {"audio_urls": []}}}
        mock_aggregate.return_value = fake_activity

        flags = run_worklog_activity_mismatch_check(session, intern.id, None)
        # Should flag performs_dependably because hours > 2.0 and zero activity
        assert len(flags) == 1
        assert flags[0]["related_parameter_key"] == "performs_dependably"
        assert "no matching GitLab commits" in flags[0]["details"]

    @patch("internship_activity_tracker.application.corroboration_service.aggregate_intern_data")
    def test_tech_keywords_no_act_accepts_responsibility(self, mock_aggregate, session):
        intern = _make_user(session, "Intern1", "intern", gitlab_username="intern1")
        # Log 1.5 hours (under significant hours threshold), but describes technical task:
        # "Fix minor layout issue and commit adjustments" (long enough > 20 chars)
        _make_worklog(
            session,
            intern,
            date(2026, 7, 6),
            "Fix minor layout issue and commit adjustments.",
            Decimal("1.50"),
            status="approved",
        )

        fake_activity = WeeklyActivity(intern_name="Intern1", gitlab_username="intern1", corpus_uid="intern1")
        fake_activity.daily_data = {"2026-07-06": {"gitlab": {"mrs": 0, "issues": 0, "commits": 0}, "corpus": {"audio_urls": []}}}
        mock_aggregate.return_value = fake_activity

        flags = run_worklog_activity_mismatch_check(session, intern.id, None)
        assert len(flags) == 1
        assert flags[0]["related_parameter_key"] == "accepts_responsibility"
        assert "zero GitLab activity" in flags[0]["details"]

    @patch("internship_activity_tracker.application.corroboration_service.aggregate_intern_data")
    def test_matching_activity_no_flags(self, mock_aggregate, session):
        intern = _make_user(session, "Intern1", "intern", gitlab_username="intern1")
        _make_worklog(
            session,
            intern,
            date(2026, 7, 6),
            "Implement main features and write unit tests.",
            Decimal("4.00"),
            status="approved",
        )

        fake_activity = WeeklyActivity(intern_name="Intern1", gitlab_username="intern1", corpus_uid="intern1")
        fake_activity.daily_data = {"2026-07-06": {"gitlab": {"mrs": 1, "issues": 0, "commits": 3}, "corpus": {"audio_urls": []}}}
        mock_aggregate.return_value = fake_activity

        flags = run_worklog_activity_mismatch_check(session, intern.id, None)
        assert len(flags) == 0

    def test_mentor_resolves_flag(self, session):
        mentor = _make_user(session, "Mentor1", "mentor")
        intern = _make_user(session, "Intern1", "intern")
        flag = CorroborationFlag(
            user_id=intern.id,
            check_type="worklog_activity_mismatch",
            related_parameter_key="performs_dependably",
            resolved=False,
            details="Test mismatch details",
        )
        session.add(flag)
        session.flush()

        res = resolve_corroboration_flag(session, mentor, flag.id, resolution_note="Valid explanation")
        assert res["resolved"] is True
        assert res["resolution_note"] == "Valid explanation"

        active = get_active_flags_for_user(session, intern.id)
        assert len(active) == 0

    def test_non_mentor_resolve_raises_forbidden(self, session):
        other_intern = _make_user(session, "Intern2", "intern")
        intern = _make_user(session, "Intern1", "intern")
        flag = CorroborationFlag(
            user_id=intern.id,
            check_type="worklog_activity_mismatch",
            related_parameter_key="performs_dependably",
            resolved=False,
            details="Test mismatch details",
        )
        session.add(flag)
        session.flush()

        with pytest.raises(ForbiddenError, match="Only mentors and admins"):
            resolve_corroboration_flag(session, other_intern, flag.id)
