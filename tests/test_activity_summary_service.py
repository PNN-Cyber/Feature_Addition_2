"""Tests for the internship activity summary service.

All tests run without a live database — mocks replace every external call.
"""

from __future__ import annotations

from datetime import date
from unittest.mock import MagicMock, patch

import pytest

from internship_activity_tracker.application.exceptions import ForbiddenError, NotFoundError

# ── Helpers ────────────────────────────────────────────────────────────────────


def _make_batch(start_date: str = "2025-01-01", batch_id: int = 10) -> MagicMock:
    b = MagicMock()
    b.id = batch_id
    b.name = f"Batch{batch_id}"
    b.start_date = start_date
    return b


def _make_intern(
    user_id: int = 2,
    name: str = "Test Intern",
    corpus_username: str = "testintern",
    gitlab_username: str = "testintern_gl",
    date_of_joining: str | None = "2025-01-15",
    batch_id: int = 10,
    batch_start: str = "2025-01-01",
    global_username: str | None = None,
    global_email: str | None = None,
) -> MagicMock:
    u = MagicMock()
    u.id = user_id
    u.role = "intern"
    u.name = name
    u.corpus_username = corpus_username
    u.gitlab_username = gitlab_username
    u.date_of_joining = date_of_joining
    u.batch_id = batch_id
    u.batch = _make_batch(start_date=batch_start, batch_id=batch_id)
    u.global_username = global_username
    u.global_email = global_email
    return u


def _make_actor(role: str = "admin", actor_id: int = 1) -> MagicMock:
    a = MagicMock()
    a.id = actor_id
    a.role = role
    a.corpus_username = f"actor{actor_id}"
    return a


def _make_weekly_activity(commits: int = 5, mrs: int = 2, issues: int = 3) -> MagicMock:
    """Build a minimal WeeklyActivity mock whose daily_data sums to the given totals."""
    wa = MagicMock()
    wa.daily_data = {
        "2025-01-20": {
            "gitlab": {
                "commits": commits,
                "mrs": mrs,
                "issues": issues,
                "time_spent_seconds": 3600,
                "mrs_open_time": 0,
                "mrs_merged_time": 0,
                "issues_open_time": 0,
                "issues_closed_time": 0,
                "active_hours": [9, 10],
                "events_by_hour": {},
            },
            "corpus": {"audio_urls": []},
        }
    }
    return wa


def _make_session() -> MagicMock:
    return MagicMock()


# ── _get_date_range ────────────────────────────────────────────────────────────


class TestGetDateRange:
    def test_uses_date_of_joining(self):
        from internship_activity_tracker.application.activity_summary_service import _get_date_range

        intern = _make_intern(date_of_joining="2025-03-01")
        start, end = _get_date_range(intern)
        assert start == date(2025, 3, 1)
        assert end == date.today()

    def test_falls_back_to_batch_start_when_no_joining_date(self):
        from internship_activity_tracker.application.activity_summary_service import _get_date_range

        intern = _make_intern(date_of_joining=None, batch_start="2025-02-15")
        start, end = _get_date_range(intern)
        assert start == date(2025, 2, 15)

    def test_falls_back_to_90_days_when_no_dates(self):
        from internship_activity_tracker.application.activity_summary_service import _get_date_range

        intern = _make_intern(date_of_joining=None)
        intern.batch = None  # no batch either
        intern.batch_id = None
        start, end = _get_date_range(intern)
        delta = (end - start).days
        # Should be close to 90 days (allow ±1 for clock drift in test env)
        assert 89 <= delta <= 91

    def test_clamps_future_start_to_today(self):
        from internship_activity_tracker.application.activity_summary_service import _get_date_range

        intern = _make_intern(date_of_joining="2099-01-01")
        start, end = _get_date_range(intern)
        assert start == date.today()


# ── _authorize_summary_access ─────────────────────────────────────────────────


class TestAuthorizeSummaryAccess:
    def test_admin_can_access_any_intern(self):
        from internship_activity_tracker.application.activity_summary_service import _authorize_summary_access

        session = _make_session()
        actor = _make_actor(role="admin")
        intern = _make_intern(user_id=99)
        # Should not raise
        _authorize_summary_access(session, actor, intern)

    def test_intern_can_access_own_summary(self):
        from internship_activity_tracker.application.activity_summary_service import _authorize_summary_access

        session = _make_session()
        actor = _make_actor(role="intern", actor_id=2)
        intern = _make_intern(user_id=2)
        # Same ID — should not raise
        _authorize_summary_access(session, actor, intern)

    def test_intern_cannot_access_another_interns_summary(self):
        from internship_activity_tracker.application.activity_summary_service import _authorize_summary_access

        session = _make_session()
        actor = _make_actor(role="intern", actor_id=1)
        intern = _make_intern(user_id=2)
        with pytest.raises(ForbiddenError):
            _authorize_summary_access(session, actor, intern)

    def test_mentor_with_batch_access_can_view(self):
        from internship_activity_tracker.application.activity_summary_service import _authorize_summary_access

        session = _make_session()
        actor = _make_actor(role="mentor", actor_id=5)
        intern = _make_intern(user_id=2, batch_id=10)
        with patch(
            "internship_activity_tracker.application.activity_summary_service.can_access_batch",
            return_value=True,
        ):
            _authorize_summary_access(session, actor, intern)  # should not raise

    def test_mentor_without_batch_access_raises(self):
        from internship_activity_tracker.application.activity_summary_service import _authorize_summary_access

        session = _make_session()
        actor = _make_actor(role="mentor", actor_id=5)
        intern = _make_intern(user_id=2, batch_id=10)
        with patch(
            "internship_activity_tracker.application.activity_summary_service.can_access_batch",
            return_value=False,
        ):
            with pytest.raises(ForbiddenError):
                _authorize_summary_access(session, actor, intern)


# ── _aggregate_gitlab ──────────────────────────────────────────────────────────


class TestAggregateGitlab:
    def test_returns_zeros_when_no_gitlab_username(self):
        from internship_activity_tracker.application.activity_summary_service import _aggregate_gitlab

        intern = _make_intern(gitlab_username="")
        result = _aggregate_gitlab(intern, MagicMock(), date(2025, 1, 1), date(2025, 1, 31))
        assert result.commits == 0
        assert result.merge_requests == 0
        assert result.issues == 0

    def test_returns_zeros_when_no_gitlab_client(self):
        from internship_activity_tracker.application.activity_summary_service import _aggregate_gitlab

        intern = _make_intern(gitlab_username="someuser")
        result = _aggregate_gitlab(intern, None, date(2025, 1, 1), date(2025, 1, 31))
        assert result.commits == 0

    def test_aggregates_daily_data_correctly(self):
        from internship_activity_tracker.application.activity_summary_service import _aggregate_gitlab

        intern = _make_intern(gitlab_username="someuser")
        wa = _make_weekly_activity(commits=5, mrs=2, issues=3)

        with patch(
            "internship_activity_tracker.application.activity_summary_service.aggregate_intern_data",
            return_value=wa,
        ):
            result = _aggregate_gitlab(intern, MagicMock(), date(2025, 1, 1), date(2025, 1, 31))

        assert result.commits == 5
        assert result.merge_requests == 2
        assert result.issues == 3
        assert result.total_time_seconds == 3600
        assert result.active_days == 1


# ── _aggregate_worklogs ────────────────────────────────────────────────────────


class TestAggregateWorklogs:
    def test_returns_unavailable_when_model_missing(self):
        from internship_activity_tracker.application.activity_summary_service import _aggregate_worklogs

        intern = _make_intern()
        session = _make_session()
        with patch(
            "internship_activity_tracker.application.activity_summary_service._try_import_worklog",
            return_value=None,
        ):
            result = _aggregate_worklogs(session, intern, date(2025, 1, 1), date(2025, 3, 31))
        assert result.available is False

    def test_counts_status_buckets_correctly(self):
        from internship_activity_tracker.application.activity_summary_service import _aggregate_worklogs

        intern = _make_intern()

        draft_wl = MagicMock()
        draft_wl.status = "draft"
        submitted_wl = MagicMock()
        submitted_wl.status = "submitted"
        approved_wl = MagicMock()
        approved_wl.status = "approved"

        # Configure fake model columns to support comparison operators
        # (Python 3.14 raises TypeError for MagicMock >= datetime.date)
        fake_col = MagicMock()
        fake_col.__ge__ = MagicMock(return_value=MagicMock())
        fake_col.__le__ = MagicMock(return_value=MagicMock())
        fake_col.__eq__ = MagicMock(return_value=MagicMock())

        FakeWorkLog = MagicMock()
        FakeWorkLog.user_id = fake_col
        FakeWorkLog.log_date = fake_col

        session = _make_session()
        session.scalars.return_value.all.return_value = [draft_wl, submitted_wl, approved_wl]

        # Also stub out select() since SA rejects MagicMock as a FROM clause
        fake_query = MagicMock()
        fake_query.where.return_value = fake_query

        with (
            patch(
                "internship_activity_tracker.application.activity_summary_service._try_import_worklog",
                return_value=FakeWorkLog,
            ),
            patch(
                "internship_activity_tracker.application.activity_summary_service.select",
                return_value=fake_query,
            ),
        ):
            result = _aggregate_worklogs(session, intern, date(2025, 1, 1), date(2025, 3, 31))

        assert result.available is True
        assert result.total_logged == 3
        assert result.draft == 1
        assert result.submitted == 2  # submitted + approved
        assert result.approved == 1


# ── _aggregate_activity_points ────────────────────────────────────────────────


class TestAggregateActivityPoints:
    def test_returns_unavailable_when_model_missing(self):
        from internship_activity_tracker.application.activity_summary_service import _aggregate_activity_points

        intern = _make_intern()
        session = _make_session()
        with patch(
            "internship_activity_tracker.application.activity_summary_service._try_import_activity_point_entry",
            return_value=None,
        ):
            result = _aggregate_activity_points(session, intern)
        assert result.available is False

    def test_counts_approved_entries(self):
        from internship_activity_tracker.application.activity_summary_service import _aggregate_activity_points

        intern = _make_intern()

        entry1 = MagicMock()
        entry1.status = "approved"
        entry1.activity_key = "hackathon"
        entry2 = MagicMock()
        entry2.status = "approved"
        entry2.activity_key = "workshop"

        FakeAPE = MagicMock()
        session = _make_session()
        session.scalars.return_value.all.return_value = [entry1, entry2]

        # Patch select so SQLAlchemy does not try to introspect the MagicMock model
        with (
            patch(
                "internship_activity_tracker.application.activity_summary_service._try_import_activity_point_entry",
                return_value=FakeAPE,
            ),
            patch(
                "internship_activity_tracker.application.activity_summary_service.select",
                return_value=MagicMock(),
            ),
        ):
            result = _aggregate_activity_points(session, intern)

        assert result.available is True
        assert result.completed_count == 2
        assert set(result.activity_keys) == {"hackathon", "workshop"}


# ── _render_summary ────────────────────────────────────────────────────────────


class TestRenderSummary:
    def _make_ctx(self, **kwargs):
        from internship_activity_tracker.application.activity_summary_service import (
            ActivityPointSummary,
            GitLabSummary,
            SkillEntry,
            SkillSummary,
            StandupSummary,
            SummaryContext,
            WorklogSummary,
        )

        return SummaryContext(
            intern_id=2,
            intern_name="Test Intern",
            corpus_username="testintern",
            gitlab_username="testintern_gl",
            start_date=date(2025, 1, 15),
            end_date=date(2025, 6, 30),
            generated_at="2025-07-01 09:00:00 IST",
            gitlab=GitLabSummary(commits=10, merge_requests=3, issues=5, total_time_seconds=7200, active_days=8),
            worklog=WorklogSummary(total_logged=25, submitted=20, approved=15, draft=5, available=True),
            standup=StandupSummary(upload_count=80, days_with_data=40, available=True),
            skills=SkillSummary(
                skills=[SkillEntry("Python", "intermediate"), SkillEntry("Django")],
                available=True,
            ),
            activity_points=ActivityPointSummary(
                completed_count=2, activity_keys=["hackathon", "workshop"], available=True
            ),
            **kwargs,
        )

    def test_render_contains_intern_name(self):
        from internship_activity_tracker.application.activity_summary_service import _render_summary

        ctx = self._make_ctx()
        content = _render_summary(ctx)
        assert "Test Intern" in content

    def test_render_contains_gitlab_section(self):
        from internship_activity_tracker.application.activity_summary_service import _render_summary

        ctx = self._make_ctx()
        content = _render_summary(ctx)
        assert "GitLab" in content
        assert "10" in content  # commits
        assert "3" in content  # mrs

    def test_render_shows_worklog_when_available(self):
        from internship_activity_tracker.application.activity_summary_service import _render_summary

        ctx = self._make_ctx()
        content = _render_summary(ctx)
        assert "Worklog" in content
        assert "25" in content  # total_logged

    def test_render_omits_worklog_when_unavailable(self):
        from internship_activity_tracker.application.activity_summary_service import (
            WorklogSummary,
            _render_summary,
        )

        ctx = self._make_ctx()
        ctx.worklog = WorklogSummary(available=False)
        content = _render_summary(ctx)
        assert "Worklog" not in content

    def test_render_omits_standup_when_unavailable(self):
        from internship_activity_tracker.application.activity_summary_service import (
            StandupSummary,
            _render_summary,
        )

        ctx = self._make_ctx()
        ctx.standup = StandupSummary(available=False)
        content = _render_summary(ctx)
        assert "Standup" not in content

    def test_render_shows_skills_when_available(self):
        from internship_activity_tracker.application.activity_summary_service import _render_summary

        ctx = self._make_ctx()
        content = _render_summary(ctx)
        assert "Python" in content
        assert "Django" in content

    def test_render_shows_activity_points_when_available(self):
        from internship_activity_tracker.application.activity_summary_service import _render_summary

        ctx = self._make_ctx()
        content = _render_summary(ctx)
        assert "Activity Point" in content
        assert "hackathon" in content

    def test_render_time_formatted_correctly(self):
        from internship_activity_tracker.application.activity_summary_service import _render_summary

        ctx = self._make_ctx()
        # 7200 seconds = 2h 0m
        content = _render_summary(ctx)
        assert "2h" in content

    def test_render_is_markdown_with_header(self):
        from internship_activity_tracker.application.activity_summary_service import _render_summary

        ctx = self._make_ctx()
        content = _render_summary(ctx)
        assert content.startswith("# Internship Activity Summary")


# ── generate_summary integration ──────────────────────────────────────────────


class TestGenerateSummary:
    def test_raises_not_found_for_missing_intern(self):
        from internship_activity_tracker.application import activity_summary_service

        session = _make_session()
        session.get.return_value = None
        actor = _make_actor(role="admin")

        with pytest.raises(NotFoundError):
            activity_summary_service.generate_summary(
                session=session,
                actor=actor,
                intern_id=999,
            )

    def test_raises_forbidden_for_non_intern_target(self):
        from internship_activity_tracker.application import activity_summary_service

        session = _make_session()
        mentor = _make_actor(role="mentor")
        mentor.role = "mentor"
        target = _make_intern(user_id=5)
        target.role = "mentor"  # Not an intern
        session.get.return_value = target
        actor = _make_actor(role="admin")

        with pytest.raises(ForbiddenError):
            activity_summary_service.generate_summary(
                session=session,
                actor=actor,
                intern_id=5,
            )

    def test_generates_summary_with_no_gitlab_client(self):
        from internship_activity_tracker.application import activity_summary_service

        intern = _make_intern(user_id=2)
        session = _make_session()
        session.get.return_value = intern

        # Mock all optional queries to return empty/unavailable
        session.scalars.return_value.all.return_value = []

        actor = _make_actor(role="admin")

        with (
            patch(
                "internship_activity_tracker.application.activity_summary_service._try_import_worklog",
                return_value=None,
            ),
            patch(
                "internship_activity_tracker.application.activity_summary_service._try_import_skill",
                return_value=None,
            ),
            patch(
                "internship_activity_tracker.application.activity_summary_service._try_import_activity_point_entry",
                return_value=None,
            ),
        ):
            result = activity_summary_service.generate_summary(
                session=session,
                actor=actor,
                intern_id=2,
                gitlab_client=None,
                corpus_token=None,
            )

        assert result.intern_name == "Test Intern"
        assert result.intern_id == 2
        assert "# Internship Activity Summary" in result.content
        assert result.document_type == "internship_summary"
        # GitLab zeros because no client
        assert result.context["gitlab"]["commits"] == 0

    def test_summary_reflects_gitlab_data_when_client_provided(self):
        from internship_activity_tracker.application import activity_summary_service

        intern = _make_intern(user_id=2)
        session = _make_session()
        session.get.return_value = intern
        session.scalars.return_value.all.return_value = []
        actor = _make_actor(role="admin")

        wa = _make_weekly_activity(commits=42, mrs=7, issues=12)

        with (
            patch(
                "internship_activity_tracker.application.activity_summary_service.aggregate_intern_data",
                return_value=wa,
            ),
            patch(
                "internship_activity_tracker.application.activity_summary_service._try_import_worklog",
                return_value=None,
            ),
            patch(
                "internship_activity_tracker.application.activity_summary_service._try_import_skill",
                return_value=None,
            ),
            patch(
                "internship_activity_tracker.application.activity_summary_service._try_import_activity_point_entry",
                return_value=None,
            ),
        ):
            result = activity_summary_service.generate_summary(
                session=session,
                actor=actor,
                intern_id=2,
                gitlab_client=MagicMock(),  # non-None triggers aggregation
                corpus_token=None,
            )

        assert result.context["gitlab"]["commits"] == 42
        assert result.context["gitlab"]["merge_requests"] == 7
        assert "42" in result.content
