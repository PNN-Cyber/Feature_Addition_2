"""Tests for glabflow-native GraphQL migration in infrastructure/gitlab.

These tests verify that the migrated subsystems (users, timelogs, merge_requests,
commits) preserve the same output shapes expected by downstream consumers.
"""

from __future__ import annotations

from typing import Any

from internship_activity_tracker.infrastructure.gitlab._helpers import parse_gid
from internship_activity_tracker.infrastructure.gitlab.users import _gql_user_to_dict


class TestParseGid:
    def test_gid_to_int(self) -> None:
        assert parse_gid("gid://gitlab/User/123") == 123
        assert parse_gid("gid://gitlab/Project/456") == 456

    def test_int_passthrough(self) -> None:
        assert parse_gid(789) == 789

    def test_none_returns_none(self) -> None:
        assert parse_gid(None) is None

    def test_malformed_returns_none(self) -> None:
        assert parse_gid("not-a-gid") is None


class TestGqlUserToDict:
    def test_normalizes_rest_shape(self) -> None:
        node = {
            "id": "gid://gitlab/User/42",
            "username": "jdoe",
            "name": "John Doe",
            "avatarUrl": "https://gitlab.example.com/avatar",
            "webUrl": "https://gitlab.example.com/jdoe",
            "publicEmail": "jdoe@example.com",
            "createdAt": "2024-01-01T00:00:00Z",
            "state": "active",
        }
        result = _gql_user_to_dict(node)
        assert result == {
            "id": 42,
            "username": "jdoe",
            "name": "John Doe",
            "avatar_url": "https://gitlab.example.com/avatar",
            "web_url": "https://gitlab.example.com/jdoe",
            "public_email": "jdoe@example.com",
            "email": "jdoe@example.com",
            "created_at": "2024-01-01T00:00:00Z",
            "state": "active",
        }

    def test_missing_public_email(self) -> None:
        node: dict[str, Any] = {
            "id": 1,
            "username": "test",
            "name": "Test User",
            "avatarUrl": None,
            "webUrl": None,
            "publicEmail": None,
            "createdAt": None,
            "state": "active",
        }
        result = _gql_user_to_dict(node)
        assert result["public_email"] == ""
        assert result["email"] == ""


class TestAggregateDailyTimeCategorized:
    """Verify consumer shape stability for timelog aggregation."""

    def test_empty_inputs(self) -> None:
        from internship_activity_tracker.infrastructure.gitlab.timelogs import (
            aggregate_daily_time_categorized,
        )

        totals, categorized, i_formal, m_formal, timestamps = aggregate_daily_time_categorized([], [], [])
        assert totals == {}
        assert categorized == {}
        assert i_formal == {}
        assert m_formal == {}
        assert timestamps == []

    def test_categorizes_timelog_by_mr_state(self) -> None:
        from internship_activity_tracker.infrastructure.gitlab.timelogs import (
            aggregate_daily_time_categorized,
        )

        timelogs = [
            {
                "time_spent": 3600,
                "spent_at": "2024-06-01T10:00:00Z",
                "merge_request_id": 100,
                "merge_request_iid": 5,
                "issue_id": None,
                "project_id": 1,
            }
        ]
        mrs = [
            {"id": 100, "iid": 5, "state": "merged", "project_id": 1}
        ]
        totals, categorized, i_formal, m_formal, _ = aggregate_daily_time_categorized(timelogs, [], mrs)

        assert totals.get("2024-06-01") == 3600
        assert categorized["2024-06-01"]["mrs_merged"] == 3600
        assert m_formal.get(100) == 3600

    def test_categorizes_timelog_by_issue_state(self) -> None:
        from internship_activity_tracker.infrastructure.gitlab.timelogs import (
            aggregate_daily_time_categorized,
        )

        timelogs = [
            {
                "time_spent": 1800,
                "spent_at": "2024-06-01T10:00:00Z",
                "issue_id": 200,
                "issue_iid": 10,
                "merge_request_id": None,
                "project_id": 1,
            }
        ]
        issues = [
            {"id": 200, "iid": 10, "state": "closed", "project_id": 1}
        ]
        totals, categorized, i_formal, m_formal, _ = aggregate_daily_time_categorized(timelogs, issues, [])

        assert totals.get("2024-06-01") == 1800
        assert categorized["2024-06-01"]["issues_closed"] == 1800
        assert i_formal.get(200) == 1800


class TestBuildDailyTimeFromTimeStats:
    """Verify supplement behavior with time_stats."""

    def test_supplements_extra_time_from_issues(self) -> None:
        from internship_activity_tracker.infrastructure.gitlab.timelogs import (
            build_daily_time_from_time_stats,
        )

        issues = [
            {
                "id": 10,
                "iid": 10,
                "project_id": 1,
                "state": "closed",
                "closed_at": "2024-06-01T12:00:00Z",
                "time_stats": {"total_time_spent": 7200},
            }
        ]
        daily_times, categorized = build_daily_time_from_time_stats(
            issues, [], None, "2024-06-01", "2024-06-01",
            issue_formal_totals={10: 3600},
        )
        assert daily_times.get("2024-06-01") == 3600
        assert categorized["2024-06-01"]["issues_closed"] == 3600


class TestFormatTimeSpent:
    def test_seconds(self) -> None:
        from internship_activity_tracker.infrastructure.gitlab.timelogs import format_time_spent

        assert format_time_spent(0) == "0 min"
        assert format_time_spent(3661) == "1 hr 1 min"
        assert format_time_spent(7200) == "2 hr 0 min"
        assert format_time_spent(900) == "15 min"


class TestMrNodeToDict:
    """Verify _mr_node_to_dict produces the expected consumer shape."""

    def test_normalizes_authored_mr(self) -> None:
        from internship_activity_tracker.infrastructure.gitlab.merge_requests import (
            _mr_node_to_dict,
        )

        node = {
            "id": "gid://gitlab/MergeRequest/42",
            "iid": 5,
            "title": "feat: add new feature",
            "description": "A description",
            "state": "opened",
            "webUrl": "https://gitlab.example.com/group/project/-/merge_requests/5",
            "createdAt": "2024-06-01T10:00:00Z",
            "mergedAt": None,
            "closedAt": None,
            "totalTimeSpent": 3600,
            "upvotes": 2,
            "userNotesCount": 3,
            "headPipeline": {"status": "success"},
            "commits": {"nodes": [{"title": "feat: add feature", "sha": "abc123"}]},
            "timelogs": {"nodes": []},
            "project": {"id": "gid://gitlab/Project/10", "fullPath": "group/project"},
        }

        mr_int_id, mr = _mr_node_to_dict(node, "Authored", "jdoe")

        assert mr_int_id == 42
        assert mr["id"] == 42
        assert mr["iid"] == 5
        assert mr["title"] == "feat: add new feature"
        assert mr["project_id"] == 10
        assert mr["project_path"] == "group/project"
        assert mr["state"] == "opened"
        assert mr["role"] == "Authored"
        assert mr["upvotes"] == 2
        assert mr["user_notes_count"] == 3
        assert mr["time_stats"]["total_time_spent"] == 3600
        assert mr["head_pipeline"]["status"] == "success"
        assert mr["_commit_msgs"] == ["feat: add feature"]
        assert mr["_username"] == "jdoe"
        assert "desc_score" in mr
        assert "quality" in mr
        assert "feedback" in mr


class TestBuildMergeRequestQuery:
    """Verify the builder-produced query strings are valid."""

    def test_authored_query_contains_expected_fields(self) -> None:
        from internship_activity_tracker.infrastructure.gitlab.merge_requests import (
            _build_mr_query,
        )

        q = _build_mr_query("Authored")
        assert "authoredMergeRequests" in q
        assert "headPipeline" in q
        assert "commits" in q
        assert "timelogs" in q
        assert "pageInfo" in q

    def test_assigned_query_contains_expected_fields(self) -> None:
        from internship_activity_tracker.infrastructure.gitlab.merge_requests import (
            _build_mr_query,
        )

        q = _build_mr_query("Assigned")
        assert "assignedMergeRequests" in q
        assert "headPipeline" in q
        assert "commits" in q
        assert "timelogs" not in q  # Assigned MRs don't fetch embedded timelogs
        assert "pageInfo" in q


class TestGetUserMrsSyncWrapper:
    def test_requires_username(self) -> None:
        from internship_activity_tracker.infrastructure.gitlab.merge_requests import get_user_mrs

        class DummyClient:
            def _run_sync(self, coro, timeout=60):  # pragma: no cover - should not be called
                raise AssertionError("_run_sync should not be used when username is missing")

        try:
            get_user_mrs(DummyClient(), 1)
        except ValueError as exc:
            assert "username is required" in str(exc)
        else:  # pragma: no cover
            raise AssertionError("ValueError expected when username is missing")

    def test_delegates_to_run_sync(self) -> None:
        from internship_activity_tracker.infrastructure.gitlab.merge_requests import get_user_mrs

        expected = ([{"id": 1, "title": "MR"}], {"total": 1})

        class DummyClient:
            def _run_sync(self, coro, timeout=60):
                assert timeout == 60
                try:
                    coro.close()
                except Exception:
                    pass
                return expected

        result = get_user_mrs(DummyClient(), 1, username="jdoe", since="2024-01-01", until="2024-01-31")
        assert result == expected


class TestCommitsClearCache:
    def test_clear_commit_cache_does_not_raise(self) -> None:
        from internship_activity_tracker.infrastructure.gitlab.commits import (
            clear_commit_cache,
        )

        clear_commit_cache()


class TestBulkUserLookupShape:
    """Verify resolve_users_bulk_async fallback returns correct shape."""

    def test_empty_usernames(self) -> None:
        import asyncio

        from internship_activity_tracker.infrastructure.gitlab.users import (
            resolve_users_bulk_async,
        )

        result = asyncio.run(resolve_users_bulk_async(None, []))
        assert result == {}


class TestProfileServiceLookup:
    def test_get_user_profile_uses_shared_lookup_helper(self, monkeypatch) -> None:
        from internship_activity_tracker.services.profile import service

        class DummyClient:
            def _get(self, *_args, **_kwargs):  # pragma: no cover - should not be called
                raise AssertionError("_get should not be used for username lookups when helper succeeds")

        expected = {"id": 42, "username": "jdoe"}

        def fake_lookup(client, username):
            assert isinstance(client, DummyClient)
            assert username == "jdoe"
            return expected

        monkeypatch.setattr(
            "internship_activity_tracker.infrastructure.gitlab.users.get_user_by_username",
            fake_lookup,
        )

        assert service.get_user_profile(DummyClient(), "jdoe") == expected
