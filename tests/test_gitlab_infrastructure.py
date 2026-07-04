"""Tests for glabflow-native GraphQL migration in infrastructure/gitlab.

These tests verify that the migrated subsystems (users, timelogs, merge_requests,
commits) preserve the same output shapes expected by downstream consumers.
"""

from __future__ import annotations

from typing import Any

import pytest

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
        mrs = [{"id": 100, "iid": 5, "state": "merged", "project_id": 1}]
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
        issues = [{"id": 200, "iid": 10, "state": "closed", "project_id": 1}]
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
            issues,
            [],
            None,
            "2024-06-01",
            "2024-06-01",
            issue_formal_totals={10: 3600},
        )
        assert daily_times.get("2024-06-01") == 3600
        assert categorized["2024-06-01"]["issues_closed"] == 3600


class TestFetchUserTimelogsFromProjectsAsync:
    def test_always_runs_project_fanout_even_when_global_timelogs_are_empty(self) -> None:
        import asyncio

        from internship_activity_tracker.infrastructure.gitlab.timelogs import (
            fetch_user_timelogs_from_projects_async,
        )

        class DummyClient:
            def __init__(self):
                self.project_calls: list[str] = []

            async def _async_get(self, path, params=None):
                if path == "/timelogs":
                    return []
                self.project_calls.append(path)
                return [{"id": 1}]

        client = DummyClient()
        logs = asyncio.run(
            fetch_user_timelogs_from_projects_async(
                client,
                42,
                [{"id": 1}, {"id": 2}],
                __import__("datetime").date(2024, 6, 1),
                __import__("datetime").date(2024, 6, 2),
                username="jdoe",
            )
        )

        # Global returns empty but per-project fanout always runs —
        # non-admin tokens get 200 [] from /timelogs even when data exists.
        assert logs == [{"id": 1}]
        assert client.project_calls == ["/projects/1/timelogs", "/projects/2/timelogs"]

    def test_falls_back_to_project_fanout_when_global_timelogs_fail(self) -> None:
        import asyncio

        from internship_activity_tracker.infrastructure.gitlab.timelogs import (
            fetch_user_timelogs_from_projects_async,
        )

        class DummyClient:
            def __init__(self):
                self.project_calls: list[str] = []

            async def _async_get(self, path, params=None):
                if path == "/timelogs":
                    raise RuntimeError("boom")
                self.project_calls.append(path)
                return [{"id": len(self.project_calls), "time_spent": 60}]

        client = DummyClient()
        logs = asyncio.run(
            fetch_user_timelogs_from_projects_async(
                client,
                42,
                [{"id": 1}, {"id": 2}],
                __import__("datetime").date(2024, 6, 1),
                __import__("datetime").date(2024, 6, 2),
                username="jdoe",
            )
        )

        assert len(logs) == 2
        assert client.project_calls == ["/projects/1/timelogs", "/projects/2/timelogs"]


class TestTimelogFallbackCallers:
    def test_aggregator_skips_rest_when_graphql_returns_empty(self, monkeypatch) -> None:
        """Empty GraphQL timelog list means the user logged no time — REST should NOT be called."""
        import asyncio
        from datetime import date

        from internship_activity_tracker.services.weekly_performance import aggregator

        aggregator._activity_cache.clear()

        async def fake_profile(*args, **kwargs):
            return (
                {"id": 42, "username": "jdoe", "name": "John Doe"},
                {"all": [{"id": 1}]},
                [],
            )

        async def fake_mrs(*args, **kwargs):
            return [], {}

        async def fake_issues(*args, **kwargs):
            return [], {}

        async def fake_graphql_timelogs(*args, **kwargs):
            return []

        rest_called: dict[str, bool] = {"value": False}

        async def fake_rest_timelogs(*args, **kwargs):
            rest_called["value"] = True
            return []

        async def fake_commits(*args, **kwargs):
            return [], {"total": 0, "morning_commits": 0, "afternoon_commits": 0}

        monkeypatch.setattr(aggregator.users, "get_user_profile_combined_async", fake_profile)
        monkeypatch.setattr(aggregator.merge_requests, "get_user_mrs_async", fake_mrs)
        monkeypatch.setattr(aggregator.issues, "get_user_issues_async", fake_issues)
        monkeypatch.setattr(aggregator, "fetch_user_timelogs_graphql", fake_graphql_timelogs)
        monkeypatch.setattr(aggregator, "fetch_user_timelogs_from_projects_async", fake_rest_timelogs)
        monkeypatch.setattr(aggregator.commits, "get_user_commits_async", fake_commits)

        result = asyncio.run(
            aggregator.aggregate_intern_data_async(
                gl_client=object(),
                gitlab_username="jdoe",
                corpus_uid="corp-1",
                intern_name="John Doe",
                start_date=date(2024, 6, 1),
                end_date=date(2024, 6, 1),
            )
        )

        assert rest_called["value"] is False
        assert result.total_weekly_time == 0

    def test_aggregator_falls_back_to_rest_when_graphql_raises(self, monkeypatch) -> None:
        """When GraphQL raises (e.g. field unavailable), REST fallback must be called."""
        import asyncio
        from datetime import date

        from internship_activity_tracker.services.weekly_performance import aggregator

        aggregator._activity_cache.clear()

        async def fake_profile(*args, **kwargs):
            return (
                {"id": 42, "username": "jdoe", "name": "John Doe"},
                {"all": [{"id": 1}]},
                [],
            )

        async def fake_mrs(*args, **kwargs):
            return [], {}

        async def fake_issues(*args, **kwargs):
            return [], {}

        async def fake_graphql_timelogs(*args, **kwargs):
            raise RuntimeError("globalTimelogs unavailable on this GitLab instance (circuit open)")

        rest_called: dict[str, bool] = {"value": False}

        async def fake_rest_timelogs(*args, **kwargs):
            rest_called["value"] = True
            return [
                {
                    "id": 1,
                    "time_spent": 1800,
                    "spent_at": "2024-06-01T10:00:00Z",
                    "issue_id": None,
                    "merge_request_id": None,
                    "project_id": 1,
                }
            ]

        async def fake_commits(*args, **kwargs):
            return [], {"total": 0, "morning_commits": 0, "afternoon_commits": 0}

        monkeypatch.setattr(aggregator.users, "get_user_profile_combined_async", fake_profile)
        monkeypatch.setattr(aggregator.merge_requests, "get_user_mrs_async", fake_mrs)
        monkeypatch.setattr(aggregator.issues, "get_user_issues_async", fake_issues)
        monkeypatch.setattr(aggregator, "fetch_user_timelogs_graphql", fake_graphql_timelogs)
        monkeypatch.setattr(aggregator, "fetch_user_timelogs_from_projects_async", fake_rest_timelogs)
        monkeypatch.setattr(aggregator.commits, "get_user_commits_async", fake_commits)

        result = asyncio.run(
            aggregator.aggregate_intern_data_async(
                gl_client=object(),
                gitlab_username="jdoe",
                corpus_uid="corp-1",
                intern_name="John Doe",
                start_date=date(2024, 6, 1),
                end_date=date(2024, 6, 1),
            )
        )

        assert rest_called["value"] is True
        assert result.total_weekly_time == 1800
        assert result.daily_data["2024-06-01"]["gitlab"]["time_spent_seconds"] == 1800

    def test_batch_falls_back_to_rest_when_graphql_returns_empty(self, monkeypatch) -> None:
        import asyncio

        from internship_activity_tracker.infrastructure.gitlab import batch, groups
        from internship_activity_tracker.infrastructure.gitlab import timelogs as timelog_module

        async def fake_user(*args, **kwargs):
            return {"id": 42, "username": "jdoe", "name": "John Doe"}

        async def fake_projects(*args, **kwargs):
            return {"all": [{"id": 1}]}

        async def fake_groups(*args, **kwargs):
            return []

        async def fake_mrs(*args, **kwargs):
            return [], {}

        async def fake_issues(*args, **kwargs):
            return [], {}

        async def fake_commits(*args, **kwargs):
            return [], {"total": 0, "morning_commits": 0, "afternoon_commits": 0}

        async def fake_graphql_timelogs(*args, **kwargs):
            return []

        rest_called: dict[str, bool] = {"value": False}

        async def fake_rest_timelogs(*args, **kwargs):
            rest_called["value"] = True
            return [
                {
                    "id": 1,
                    "time_spent": 2400,
                    "spent_at": "2024-06-01T12:00:00Z",
                    "issue_id": None,
                    "merge_request_id": None,
                    "project_id": 1,
                }
            ]

        monkeypatch.setattr(batch.users, "get_user_by_username_async", fake_user)
        monkeypatch.setattr(batch.projects, "get_user_projects_async", fake_projects)
        monkeypatch.setattr(groups, "get_user_groups_async", fake_groups)
        monkeypatch.setattr(batch.merge_requests, "get_user_mrs_async", fake_mrs)
        monkeypatch.setattr(batch.issues, "get_user_issues_async", fake_issues)
        monkeypatch.setattr(batch.commits, "get_user_commits_async", fake_commits)
        monkeypatch.setattr(timelog_module, "fetch_user_timelogs_graphql", fake_graphql_timelogs)
        monkeypatch.setattr(timelog_module, "fetch_user_timelogs_from_projects_async", fake_rest_timelogs)

        class DummyClient:
            def batch_evaluate_issues_efficiently(self, issues):
                return {}

            def batch_evaluate_mrs_efficiently(self, mrs):
                return {}

        result = asyncio.run(
            batch.process_single_user_async(
                client=DummyClient(),
                username="jdoe",
                since="2024-06-01",
                until="2024-06-01",
                skip_commits=True,
            )
        )

        assert rest_called["value"] is True
        # pyrefly: ignore [unsupported-operation]
        assert result["status"] == "Success"
        # pyrefly: ignore [unsupported-operation]
        assert result["data"]["total_time_spent_seconds"] == 2400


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
        assert "totalTimeSpent" in q
        assert "timeStats" not in q
        assert "pageInfo" in q

    def test_assigned_query_contains_expected_fields(self) -> None:
        from internship_activity_tracker.infrastructure.gitlab.merge_requests import (
            _build_mr_query,
        )

        q = _build_mr_query("Assigned")
        assert "assignedMergeRequests" in q
        assert "headPipeline" in q
        assert "commits" in q
        assert "totalTimeSpent" in q
        assert "timeStats" not in q
        assert "timelogs" in q  # Assigned MRs now fetch embedded timelogs directly from GraphQL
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

    def test_clear_commit_cache_flushes_registered_caches(self) -> None:
        from internship_activity_tracker.infrastructure.gitlab.commits import (
            clear_commit_cache,
            register_rest_cache,
        )

        class DummyCache:
            def __init__(self) -> None:
                self.cleared = False

            def clear(self) -> None:
                self.cleared = True

        cache = DummyCache()
        register_rest_cache(cache)

        clear_commit_cache()

        assert cache.cleared is True


class TestBulkUserLookupShape:
    """Verify resolve_users_bulk_async fallback returns correct shape."""

    def test_empty_usernames(self) -> None:
        import asyncio

        from internship_activity_tracker.infrastructure.gitlab.users import (
            resolve_users_bulk_async,
        )

        result = asyncio.run(resolve_users_bulk_async(None, []))
        assert result == {}


class TestUsersQueryBuilder:
    def test_users_query_omits_unsupported_state_argument(self) -> None:
        from internship_activity_tracker.infrastructure.gitlab.users import (
            _build_users_query,
        )

        query = str(_build_users_query())

        assert "users(" in query
        assert "state:" not in query
        assert "[String!]" in query
        assert "publicEmail" not in query


class TestFetchUserTimelogsGraphql:
    async def test_returns_empty_list_immediately(self) -> None:
        """The graphQL timelog path is disabled because the GitLab instance
        (code.swecha.org) does not expose the ``globalTimelogs`` field.
        This test confirms the function returns [] immediately without
        making any network calls."""
        from datetime import date

        import internship_activity_tracker.infrastructure.gitlab.timelogs as _tl_mod
        from internship_activity_tracker.infrastructure.gitlab.timelogs import (
            fetch_user_timelogs_graphql,
        )

        _tl_mod._gql_timelogs_available = False

        class DummyClient:
            async def _ensure_graphql_client(self):
                raise RuntimeError("_ensure_graphql_client should not be called")

        with pytest.raises(RuntimeError, match="circuit open"):
            await fetch_user_timelogs_graphql(
                DummyClient(),
                "jdoe",
                date(2024, 6, 1),
                date(2024, 6, 30),
            )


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

    def test_get_user_profile_falls_back_to_rest_when_graphql_lookup_raises(self, monkeypatch) -> None:
        from internship_activity_tracker.services.profile import service

        calls: list[tuple[str, dict | None]] = []

        class DummyClient:
            def _get(self, endpoint, params=None):
                calls.append((endpoint, params))
                if params == {"username": "jdoe"}:
                    return [{"id": 7, "username": "jdoe"}]
                raise AssertionError("unexpected REST fallback path")

        def fake_lookup(_client, _username):
            raise RuntimeError("GraphQL failed")

        monkeypatch.setattr(
            "internship_activity_tracker.infrastructure.gitlab.users.get_user_by_username",
            fake_lookup,
        )

        assert service.get_user_profile(DummyClient(), "jdoe") == {"id": 7, "username": "jdoe"}
        assert calls == [("/users", {"username": "jdoe"})]

    def test_get_user_profile_uses_search_when_username_lookup_is_empty(self, monkeypatch) -> None:
        from internship_activity_tracker.services.profile import service

        calls: list[tuple[str, dict | None]] = []

        class DummyClient:
            def _get(self, endpoint, params=None):
                calls.append((endpoint, params))
                if params == {"username": "jdoe"}:
                    return []
                if params == {"search": "jdoe"}:
                    return [{"id": 9, "username": "jdoe"}]
                raise AssertionError("unexpected REST fallback path")

        monkeypatch.setattr(
            "internship_activity_tracker.infrastructure.gitlab.users.get_user_by_username",
            lambda _client, _username: None,
        )

        assert service.get_user_profile(DummyClient(), "jdoe") == {"id": 9, "username": "jdoe"}
        assert calls == [
            ("/users", {"username": "jdoe"}),
            ("/users", {"search": "jdoe"}),
        ]


class TestParseGidHardening:
    def test_parse_gid_returns_none_for_unexpected_types(self) -> None:
        # pyrefly: ignore [bad-argument-type]
        assert parse_gid({"gid": "gid://gitlab/User/1"}) is None
        # pyrefly: ignore [bad-argument-type]
        assert parse_gid(12.34) is None


class TestComplianceService:
    def test_get_gitlab_profile_keeps_timelogs_out_of_core_profile(self, monkeypatch) -> None:
        from internship_activity_tracker.application import compliance_service

        class _MockClient:
            pass

        async def _mock_combined(*args, **kwargs):
            return (
                {"id": 42, "username": "jdoe"},
                {"all": [{"id": 1}]},
                [],
            )

        async def _mock_mrs(*args, **kwargs):
            return [], {"total": 0, "merged": 0, "opened": 0, "assigned": 0}

        async def _mock_issues(*args, **kwargs):
            return [], {"total": 0, "opened": 0, "closed": 0, "assigned": 0}

        async def _unexpected_timelogs(*args, **kwargs):
            raise AssertionError("timelog fetch should not run inside core profile assembly")

        monkeypatch.setattr(compliance_service.users, "get_user_profile_combined_async", _mock_combined)
        monkeypatch.setattr(compliance_service.merge_requests, "get_user_mrs_async", _mock_mrs)
        monkeypatch.setattr(compliance_service.issues, "get_user_issues_async", _mock_issues)
        monkeypatch.setattr(compliance_service, "_fetch_timelogs_for_profile", _unexpected_timelogs)

        result = compliance_service.get_gitlab_profile(_MockClient(), "jdoe")

        assert result["status"] == "Success"
        assert result["data"]["timelogs"] == []

    def test_candidate_commit_projects_prefers_activity_projects(self) -> None:
        from internship_activity_tracker.application import compliance_service

        all_projects = [
            {"id": 1, "name_with_namespace": "a"},
            {"id": 2, "name_with_namespace": "b"},
            {"id": 3, "name_with_namespace": "c"},
        ]
        projects, missing, explicit = compliance_service._candidate_commit_projects(
            all_projects,
            user_mrs=[{"project_id": 2}, {"project_id": 2}],
            user_issues=[{"project_id": 1}],
            raw_timelogs=[{"project_id": 3}, {"project_id": 1}],
        )

        assert [p["id"] for p in projects] == [2, 1, 3]
        assert missing == []
        assert explicit is False

    def test_candidate_commit_projects_respects_explicit_project_ids(self) -> None:
        from internship_activity_tracker.application import compliance_service

        all_projects = [
            {"id": 1, "name_with_namespace": "a"},
            {"id": 2, "name_with_namespace": "b"},
        ]
        projects, missing, explicit = compliance_service._candidate_commit_projects(
            all_projects,
            project_ids=[2, 3],
            user_mrs=[{"project_id": 1}],
        )

        assert [p["id"] for p in projects] == [2]
        assert missing == [{"id": 3}]
        assert explicit is True

    def test_get_user_commits_uses_cached_payload(self) -> None:
        # pyrefly: ignore [missing-import]
        from app.session_store import SessionData
        from internship_activity_tracker.application import compliance_service

        session = SessionData()
        expected = {
            "username": "jdoe",
            "status": "Success",
            "error": None,
            "commits": [{"short_id": "abc123"}],
            "commit_stats": {"total": 1},
        }
        session.compliance_snapshot = {
            "username": "jdoe",
            "since": "2024-06-01",
            "until": "2024-06-30",
            "project_ids": (),
            "commits_payload": expected,
        }

        result = compliance_service.get_user_commits(
            object(),
            "jdoe",
            since="2024-06-01",
            until="2024-06-30",
            browser_session=session,
        )

        assert result == expected

    def test_get_corpus_files_uses_existing_media_extraction(self, monkeypatch) -> None:
        from internship_activity_tracker.application import compliance_service

        class DummyCorpusClient:
            def __init__(self) -> None:
                self.token = ""

            def fetch_records(self, username, start_date=None, end_date=None):
                assert username == "jdoe"
                assert start_date == "2024-06-01"
                assert end_date == "2024-06-30"
                return [{"file_url": "https://example.com/a.mp3", "media_type": "audio"}]

            def extract_all_media(self, records):
                assert len(records) == 1
                return {"audio": [{"url": "https://example.com/a.mp3"}], "image": [], "video": [], "file": []}

        monkeypatch.setattr(compliance_service, "CorpusClient", DummyCorpusClient)

        result = compliance_service.get_corpus_files(
            "token-123",
            "jdoe",
            since="2024-06-01",
            until="2024-06-30",
        )

        assert result == {
            "audio": [{"url": "https://example.com/a.mp3"}],
            "image": [],
            "video": [],
            "file": [],
        }

    def test_get_user_detail_includes_readme_and_corpus_files(self, monkeypatch) -> None:
        # pyrefly: ignore [missing-import]
        from app.session_store import SessionData
        from internship_activity_tracker.application import compliance_service

        class _MockClient:
            def batch_evaluate_issues_efficiently(self, issues):
                return []

            def batch_evaluate_mrs_efficiently(self, mrs):
                return []

        profile_result = {
            "username": "jdoe",
            "status": "Success",
            "error": None,
            "data": {
                "user": {"username": "jdoe"},
                "projects": {"all": [{"id": 1}]},
            },
        }

        async def _mock_get_gitlab_profile(
            client, username, browser_session=None, since=None, until=None, project_ids=None
        ):
            import copy

            return copy.deepcopy(profile_result)

        async def _mock_get_user_commits(client, user_obj, projects, since=None, until=None):
            return [{"short_id": "abc123"}], {"total": 1}

        monkeypatch.setattr(compliance_service, "_get_gitlab_profile_async", _mock_get_gitlab_profile)
        monkeypatch.setattr(compliance_service._commits, "get_user_commits_async", _mock_get_user_commits)
        monkeypatch.setattr(
            compliance_service.profile_service,
            "check_profile_readme",
            lambda _client, username: {"exists": True, "username": username},
        )
        monkeypatch.setattr(
            compliance_service,
            "get_corpus_files",
            lambda token, username, since=None, until=None: {
                "audio": [{"url": "https://example.com/a.mp3"}],
                "image": [],
                "video": [],
                "file": [],
            },
        )

        session = SessionData()
        result = compliance_service.get_user_detail(
            _MockClient(),
            "jdoe",
            since="2024-06-01",
            until="2024-06-30",
            browser_session=session,
            corpus_token="token-123",
            corpus_username="jdoe-corpus",
        )

        assert result["profile"]["data"]["profile_readme"] == {"exists": True, "username": "jdoe"}
        assert result["profile"]["data"]["corpus_files"]["audio"] == [{"url": "https://example.com/a.mp3"}]
        assert result["commits"]["commits"] == [{"short_id": "abc123"}]
        assert session.compliance_snapshot["user_obj"] == {"username": "jdoe"}
        assert session.compliance_snapshot["projects"] == {"all": [{"id": 1}]}
        assert session.compliance_snapshot["commits_payload"]["commit_stats"] == {"total": 1}

    def test_get_user_detail_overlaps_commit_readme_and_corpus_work(self, monkeypatch) -> None:
        import asyncio
        import threading

        from internship_activity_tracker.application import compliance_service

        class _MockClient:
            def batch_evaluate_issues_efficiently(self, issues):
                return []

            def batch_evaluate_mrs_efficiently(self, mrs):
                return []

        profile_result = {
            "username": "jdoe",
            "status": "Success",
            "error": None,
            "data": {
                "user": {"username": "jdoe"},
                "projects": {"all": [{"id": 1}]},
            },
        }

        async def _mock_get_gitlab_profile(
            client, username, browser_session=None, since=None, until=None, project_ids=None
        ):
            import copy

            return copy.deepcopy(profile_result)

        readme_called = threading.Event()
        corpus_called = threading.Event()

        async def _mock_get_user_commits(client, user_obj, projects, since=None, until=None):
            for _ in range(50):
                if readme_called.is_set() and corpus_called.is_set():
                    break
                await asyncio.sleep(0.01)
            return [{"short_id": "abc123"}], {"total": 1}

        def _mock_check_profile_readme(_client, _username):
            readme_called.set()
            return {"exists": True}

        def _mock_get_corpus_files(_token, _username, since=None, until=None):
            corpus_called.set()
            return {"audio": [], "image": [], "video": [], "file": []}

        monkeypatch.setattr(compliance_service, "_get_gitlab_profile_async", _mock_get_gitlab_profile)
        monkeypatch.setattr(compliance_service._commits, "get_user_commits_async", _mock_get_user_commits)
        monkeypatch.setattr(compliance_service.profile_service, "check_profile_readme", _mock_check_profile_readme)
        monkeypatch.setattr(compliance_service, "get_corpus_files", _mock_get_corpus_files)

        result = compliance_service.get_user_detail(
            _MockClient(),
            "jdoe",
            corpus_token="token-123",
            corpus_username="jdoe-corpus",
        )

        assert readme_called.is_set() is True
        assert corpus_called.is_set() is True
        assert result["commits"]["commits"] == [{"short_id": "abc123"}]

    def test_get_user_detail_attaches_supplemental_timelogs(self, monkeypatch) -> None:
        from internship_activity_tracker.application import compliance_service

        class _MockClient:
            def batch_evaluate_issues_efficiently(self, issues):
                return []

            def batch_evaluate_mrs_efficiently(self, mrs):
                return []

            _last_graphql_init_total_seconds = 0.0
            _last_rest_init_total_seconds = 0.0

        profile_result = {
            "username": "jdoe",
            "status": "Success",
            "error": None,
            "data": {
                "user": {"id": 42, "username": "jdoe"},
                "projects": {"all": [{"id": 1}]},
                "mrs": [],
                "mr_stats": {"total": 0, "merged": 0, "opened": 0, "assigned": 0},
                "issues": [
                    {"id": 10, "iid": 10, "title": "Issue", "project_id": 1, "time_stats": {"total_time_spent": 0}}
                ],
                "issue_stats": {"total": 1, "opened": 1, "closed": 0, "assigned": 0},
                "timelogs": [],
            },
        }

        async def _mock_get_gitlab_profile(
            client, username, browser_session=None, since=None, until=None, project_ids=None
        ):
            import copy

            return copy.deepcopy(profile_result)

        async def _mock_get_user_commits(client, user_obj, projects, since=None, until=None):
            return [], {"total": 0}

        async def _mock_timelogs(*args, **kwargs):
            return [{"issue_id": 10, "project_id": 1, "time_spent": 120, "spent_at": "2024-06-01"}]

        monkeypatch.setattr(compliance_service, "_get_gitlab_profile_async", _mock_get_gitlab_profile)
        monkeypatch.setattr(compliance_service._commits, "get_user_commits_async", _mock_get_user_commits)
        monkeypatch.setattr(compliance_service, "_fetch_timelogs_for_profile", _mock_timelogs)
        monkeypatch.setattr(
            compliance_service,
            "aggregate_daily_time_categorized",
            lambda raw_timelogs, user_issues, user_mrs: (
                {"2024-06-01": 120},
                {"2024-06-01": {"issues_open": 120}},
                {},
                {},
                None,
            ),
        )
        monkeypatch.setattr(
            compliance_service,
            "build_daily_time_from_time_stats",
            lambda *args, **kwargs: (kwargs["existing_daily_times"], kwargs["existing_categorized"]),
        )
        monkeypatch.setattr(
            compliance_service.profile_service,
            "check_profile_readme",
            lambda _client, username: {"exists": True, "username": username},
        )

        result = compliance_service.get_user_detail(_MockClient(), "jdoe")

        assert result["profile"]["data"]["timelogs"] == [
            {"issue_id": 10, "project_id": 1, "time_spent": 120, "spent_at": "2024-06-01"}
        ]
        assert result["profile"]["data"]["issues"][0]["timelogs"] == [
            {"time_spent": 120, "spent_at": "2024-06-01", "summary": None}
        ]

    def test_get_user_detail_skips_corpus_files_without_token(self, monkeypatch) -> None:
        from internship_activity_tracker.application import compliance_service

        class _MockClient:
            def batch_evaluate_issues_efficiently(self, issues):
                return []

            def batch_evaluate_mrs_efficiently(self, mrs):
                return []

        profile_result = {
            "username": "jdoe",
            "status": "Success",
            "error": None,
            "data": {
                "user": {"username": "jdoe"},
                "projects": {"all": []},
            },
        }

        async def _mock_get_gitlab_profile(
            client, username, browser_session=None, since=None, until=None, project_ids=None
        ):
            import copy

            return copy.deepcopy(profile_result)

        async def _mock_get_user_commits(client, user_obj, projects, since=None, until=None):
            return [], {}

        monkeypatch.setattr(compliance_service, "_get_gitlab_profile_async", _mock_get_gitlab_profile)
        monkeypatch.setattr(compliance_service._commits, "get_user_commits_async", _mock_get_user_commits)
        monkeypatch.setattr(
            compliance_service.profile_service,
            "check_profile_readme",
            lambda _client, _username: {"exists": False},
        )

        result = compliance_service.get_user_detail(_MockClient(), "jdoe")

        assert result["profile"]["data"]["profile_readme"] == {"exists": False}
        assert "corpus_files" not in result["profile"]["data"]

    def test_get_user_detail_uses_candidate_projects_without_fallback_when_commits_found(self, monkeypatch) -> None:
        from internship_activity_tracker.application import compliance_service

        class _MockClient:
            def batch_evaluate_issues_efficiently(self, issues):
                return []

            def batch_evaluate_mrs_efficiently(self, mrs):
                return []

        profile_result = {
            "username": "jdoe",
            "status": "Success",
            "error": None,
            "data": {
                "user": {"username": "jdoe"},
                "projects": {"all": [{"id": 1}, {"id": 2}, {"id": 3}]},
                "mrs": [{"project_id": 2, "role": "Authored"}],
                "issues": [{"project_id": 1, "role": "Author"}],
                "timelogs": [],
            },
        }

        async def _mock_get_gitlab_profile(
            client, username, browser_session=None, since=None, until=None, project_ids=None
        ):
            import copy

            return copy.deepcopy(profile_result)

        calls: list[list[int]] = []

        async def _mock_get_user_commits(client, user_obj, projects, since=None, until=None):
            calls.append([p.get("id") for p in projects])
            return ([{"short_id": "abc123"}], {"total": 1})

        monkeypatch.setattr(compliance_service, "_get_gitlab_profile_async", _mock_get_gitlab_profile)
        monkeypatch.setattr(compliance_service._commits, "get_user_commits_async", _mock_get_user_commits)
        monkeypatch.setattr(
            compliance_service.profile_service,
            "check_profile_readme",
            lambda _client, _username: {"exists": False},
        )

        result = compliance_service.get_user_detail(_MockClient(), "jdoe")

        assert result["commits"]["commits"] == [{"short_id": "abc123"}]
        assert calls == [[2, 1]]

    def test_get_user_detail_falls_back_to_full_projects_when_candidate_scan_is_empty(self, monkeypatch) -> None:
        from internship_activity_tracker.application import compliance_service

        class _MockClient:
            def batch_evaluate_issues_efficiently(self, issues):
                return []

            def batch_evaluate_mrs_efficiently(self, mrs):
                return []

        profile_result = {
            "username": "jdoe",
            "status": "Success",
            "error": None,
            "data": {
                "user": {"username": "jdoe"},
                "projects": {"all": [{"id": 1}, {"id": 2}, {"id": 3}]},
                "mrs": [{"project_id": 2, "role": "Authored"}],
                "issues": [{"project_id": 1, "role": "Author"}],
                "timelogs": [],
            },
        }

        async def _mock_get_gitlab_profile(
            client, username, browser_session=None, since=None, until=None, project_ids=None
        ):
            import copy

            return copy.deepcopy(profile_result)

        calls: list[list[int]] = []

        async def _mock_get_user_commits(client, user_obj, projects, since=None, until=None):
            project_ids = [p.get("id") for p in projects]
            calls.append(project_ids)
            if project_ids == [2, 1]:
                return ([], {"total": 0})
            return ([{"short_id": "fallback"}], {"total": 1})

        monkeypatch.setattr(compliance_service, "_get_gitlab_profile_async", _mock_get_gitlab_profile)
        monkeypatch.setattr(compliance_service._commits, "get_user_commits_async", _mock_get_user_commits)
        monkeypatch.setattr(
            compliance_service.profile_service,
            "check_profile_readme",
            lambda _client, _username: {"exists": False},
        )

        result = compliance_service.get_user_detail(_MockClient(), "jdoe")

        assert result["commits"]["commits"] == [{"short_id": "fallback"}]
        assert calls == [[2, 1], [1, 2, 3]]

    def test_get_gitlab_profile_tolerates_issue_fetch_failure(self, monkeypatch) -> None:
        import asyncio

        from internship_activity_tracker.application import compliance_service

        profile_combined = (
            {"id": 42, "username": "jdoe"},
            {"all": [{"id": 1}]},
            [{"id": 9, "name": "group"}],
        )

        async def _mock_profile_combined(client, username):
            return profile_combined

        async def _mock_mrs(client, user_id, username=None, since=None, until=None, project_ids=None):
            return ([{"id": 11, "role": "Authored"}], {"total": 1, "merged": 0, "opened": 1, "assigned": 0})

        async def _mock_issues(client, user_id, username=None, since=None, until=None, project_ids=None):
            raise RuntimeError("issues boom")

        async def _mock_timelogs(client, username, since, until, user_id=None, all_projs=None):
            return [{"merge_request_id": 11, "time_spent": 120, "spent_at": "2024-06-01T10:00:00Z"}]

        monkeypatch.setattr(compliance_service.users, "get_user_profile_combined_async", _mock_profile_combined)
        monkeypatch.setattr(compliance_service.merge_requests, "get_user_mrs_async", _mock_mrs)
        monkeypatch.setattr(compliance_service.issues, "get_user_issues_async", _mock_issues)
        monkeypatch.setattr(compliance_service, "_fetch_timelogs_for_profile", _mock_timelogs)

        result = asyncio.run(compliance_service._get_gitlab_profile_async(object(), "jdoe"))

        assert result["status"] == "Success"
        assert result["data"]["mrs"][0]["timelogs"] == []
        assert result["data"]["timelogs"] == []
        assert result["data"]["issues"] == []
        assert result["data"]["issue_stats"] == {"total": 0, "opened": 0, "closed": 0, "assigned": 0}

    # --- tail-phase failure handling ---

    def test_get_user_detail_readme_raise_still_returns_payload(self, monkeypatch) -> None:
        # pyrefly: ignore [missing-import]
        from app.session_store import SessionData
        from internship_activity_tracker.application import compliance_service

        class _MockClient:
            def batch_evaluate_issues_efficiently(self, issues):
                return []

            def batch_evaluate_mrs_efficiently(self, mrs):
                return []

        profile_result = {
            "username": "jdoe",
            "status": "Success",
            "error": None,
            "data": {
                "user": {"username": "jdoe"},
                "projects": {"all": [{"id": 1}]},
            },
        }

        async def _mock_get_gitlab_profile(
            client, username, browser_session=None, since=None, until=None, project_ids=None
        ):
            import copy

            return copy.deepcopy(profile_result)

        async def _mock_get_user_commits(client, user_obj, projects, since=None, until=None):
            return [{"short_id": "abc123"}], {"total": 1}

        monkeypatch.setattr(compliance_service, "_get_gitlab_profile_async", _mock_get_gitlab_profile)
        monkeypatch.setattr(compliance_service._commits, "get_user_commits_async", _mock_get_user_commits)
        monkeypatch.setattr(
            compliance_service.profile_service,
            "check_profile_readme",
            lambda _client, _username: (_ for _ in ()).throw(RuntimeError("README API down")),
        )

        session = SessionData()
        result = compliance_service.get_user_detail(_MockClient(), "jdoe", browser_session=session)

        assert result["profile"]["data"]["profile_readme"] == {"exists": False}
        assert result["commits"]["commits"] == [{"short_id": "abc123"}]

    def test_get_user_detail_corpus_raise_still_returns_payload(self, monkeypatch) -> None:
        # pyrefly: ignore [missing-import]
        from app.session_store import SessionData
        from internship_activity_tracker.application import compliance_service

        class _MockClient:
            def batch_evaluate_issues_efficiently(self, issues):
                return []

            def batch_evaluate_mrs_efficiently(self, mrs):
                return []

        profile_result = {
            "username": "jdoe",
            "status": "Success",
            "error": None,
            "data": {
                "user": {"username": "jdoe"},
                "projects": {"all": [{"id": 1}]},
            },
        }

        async def _mock_get_gitlab_profile(
            client, username, browser_session=None, since=None, until=None, project_ids=None
        ):
            import copy

            return copy.deepcopy(profile_result)

        async def _mock_get_user_commits(client, user_obj, projects, since=None, until=None):
            return [{"short_id": "abc123"}], {"total": 1}

        monkeypatch.setattr(compliance_service, "_get_gitlab_profile_async", _mock_get_gitlab_profile)
        monkeypatch.setattr(compliance_service._commits, "get_user_commits_async", _mock_get_user_commits)
        monkeypatch.setattr(
            compliance_service.profile_service,
            "check_profile_readme",
            lambda _client, _username: {"exists": True},
        )
        monkeypatch.setattr(
            compliance_service,
            "get_corpus_files",
            lambda token, username, since=None, until=None: (_ for _ in ()).throw(RuntimeError("Corpus down")),
        )

        session = SessionData()
        result = compliance_service.get_user_detail(
            _MockClient(),
            "jdoe",
            browser_session=session,
            corpus_token="tok",
        )

        assert result["profile"]["data"]["profile_readme"] == {"exists": True}
        assert result["profile"]["data"]["corpus_files"] == {"audio": [], "image": [], "video": [], "file": []}
        assert result["commits"]["commits"] == [{"short_id": "abc123"}]


class TestGitLabOAuthFlow:
    def test_login_redirect_sets_session_cookie_on_redirect_response(self, monkeypatch) -> None:
        from starlette.requests import Request
        from starlette.responses import Response

        # pyrefly: ignore [missing-import]
        from app.routers import auth

        # pyrefly: ignore [missing-import]
        from app.session_store import _SESSIONS, SESSION_COOKIE_NAME

        _SESSIONS.clear()
        monkeypatch.setattr(auth, "build_gitlab_authorize_url", lambda: ("https://code.swecha.org/oauth", "state-123"))

        request = Request({"type": "http", "headers": [], "query_string": b"", "path": "/api/gitlab/login"})
        response = Response()

        redirect = auth.gitlab_login(request, response, current_user=object())

        assert redirect.headers["location"] == "https://code.swecha.org/oauth"
        set_cookie = redirect.headers.get("set-cookie", "")
        assert SESSION_COOKIE_NAME in set_cookie
        assert len(_SESSIONS) == 1
        session = next(iter(_SESSIONS.values()))
        assert session.gitlab_oauth_state == "state-123"

    def test_callback_succeeds_with_matching_state(self, monkeypatch) -> None:
        from starlette.requests import Request
        from starlette.responses import Response

        # pyrefly: ignore [missing-import]
        from app.routers import auth

        # pyrefly: ignore [missing-import]
        from app.session_store import _SESSIONS, SESSION_COOKIE_NAME

        _SESSIONS.clear()
        sid = "session-1"

        class DummySession:
            gitlab_oauth_state = "state-123"
            gitlab_token = ""
            gitlab_url = ""
            gitlab_auth_type = ""
            gitlab_user = {}
            gitlab_error = ""

        _SESSIONS[sid] = DummySession()
        validate_calls: list[dict[str, Any]] = []
        monkeypatch.setattr(auth, "exchange_gitlab_code", lambda code: {"access_token": "oauth-token"})

        def fake_validate(*args, **kwargs):
            validate_calls.append(kwargs)
            return {"username": "jdoe"}

        monkeypatch.setattr(auth, "validate_gitlab_access_token", fake_validate)
        monkeypatch.setattr(auth, "update_gitlab_username_from_session", lambda *args, **kwargs: None)

        headers = [(b"cookie", f"{SESSION_COOKIE_NAME}={sid}".encode())]
        request = Request(
            {"type": "http", "headers": headers, "query_string": b"", "path": "/api/auth/gitlab/callback"}
        )
        response = Response()

        redirect = auth.gitlab_callback(
            "code-1",
            "state-123",
            request,
            response,
            db=object(),
            current_user=object(),
        )

        assert redirect.status_code in (302, 307)
        assert redirect.headers["location"].endswith("/compliance/profile")
        assert _SESSIONS[sid].gitlab_token == "oauth-token"
        assert _SESSIONS[sid].gitlab_oauth_state == ""
        assert validate_calls == [{"is_oauth": True, "prefer_rest": True}]

    def test_callback_rejects_missing_session(self) -> None:
        from fastapi import HTTPException
        from starlette.requests import Request
        from starlette.responses import Response

        # pyrefly: ignore [missing-import]
        from app.routers import auth

        # pyrefly: ignore [missing-import]
        from app.session_store import _SESSIONS, SESSION_COOKIE_NAME

        _SESSIONS.clear()
        headers = [(b"cookie", f"{SESSION_COOKIE_NAME}=missing".encode())]
        request = Request(
            {"type": "http", "headers": headers, "query_string": b"", "path": "/api/auth/gitlab/callback"}
        )

        try:
            auth.gitlab_callback(
                "code-1",
                "state-123",
                request,
                Response(),
                db=object(),
                current_user=object(),
            )
        except HTTPException as exc:
            assert exc.status_code == 400
            assert exc.detail == "Missing GitLab OAuth session."
        else:  # pragma: no cover
            raise AssertionError("Expected HTTPException")

    def test_callback_rejects_mismatched_state(self) -> None:
        from fastapi import HTTPException
        from starlette.requests import Request
        from starlette.responses import Response

        # pyrefly: ignore [missing-import]
        from app.routers import auth

        # pyrefly: ignore [missing-import]
        from app.session_store import _SESSIONS, SESSION_COOKIE_NAME

        _SESSIONS.clear()
        sid = "session-1"

        class DummySession:
            gitlab_oauth_state = "state-123"
            gitlab_token = ""
            gitlab_url = ""
            gitlab_auth_type = ""
            gitlab_user = {}
            gitlab_error = ""

        _SESSIONS[sid] = DummySession()
        headers = [(b"cookie", f"{SESSION_COOKIE_NAME}={sid}".encode())]
        request = Request(
            {"type": "http", "headers": headers, "query_string": b"", "path": "/api/auth/gitlab/callback"}
        )

        try:
            auth.gitlab_callback(
                "code-1",
                "wrong-state",
                request,
                Response(),
                db=object(),
                current_user=object(),
            )
        except HTTPException as exc:
            assert exc.status_code == 400
            assert exc.detail == "Invalid GitLab OAuth state."
        else:  # pragma: no cover
            raise AssertionError("Expected HTTPException")


class TestGetUserFromToken:
    def test_prefers_rest_for_auth_critical_lookups(self, monkeypatch) -> None:
        from internship_activity_tracker.infrastructure.gitlab import network

        calls: list[str] = []

        def fake_run_sync(coro, timeout=60):
            code_name = getattr(getattr(coro, "cr_code", None), "co_name", "")
            if code_name == "_fetch_rest":
                calls.append("rest")
                coro.close()
                return {"id": 1, "username": "jdoe", "name": "John Doe"}
            calls.append("graphql")
            coro.close()
            return {"id": "gid://gitlab/User/1", "username": "jdoe", "name": "John Doe"}

        monkeypatch.setattr(network, "_run_sync", fake_run_sync)

        user = network.get_user_from_token("https://code.swecha.org", "token-1", is_oauth=True, prefer_rest=True)

        assert user["username"] == "jdoe"
        assert calls == ["rest"]

    def test_current_user_query_only_requests_supported_fields(self) -> None:
        from internship_activity_tracker.infrastructure.gitlab.network import (
            _build_current_user_query,
        )

        query = str(_build_current_user_query())

        assert "currentUser" in query
        assert "publicEmail" in query
        assert "webUrl" in query
        assert "publicPosition" not in query
        assert "websiteUrl" not in query
        assert "isAdmin" not in query


class TestValidateGitlabAccessToken:
    def test_prefers_rest_when_requested(self, monkeypatch) -> None:
        from internship_activity_tracker.application import auth_service

        captured: dict[str, Any] = {}

        def fake_get_user_from_token(base_url, token, *, is_oauth=False, prefer_rest=False):
            captured["base_url"] = base_url
            captured["token"] = token
            captured["is_oauth"] = is_oauth
            captured["prefer_rest"] = prefer_rest
            return {"username": "jdoe"}

        monkeypatch.setattr(auth_service, "get_user_from_token", fake_get_user_from_token)

        user = auth_service.validate_gitlab_access_token(
            "https://code.swecha.org",
            "oauth-token",
            is_oauth=True,
            prefer_rest=True,
        )

        assert user == {"username": "jdoe"}
        assert captured["prefer_rest"] is True

    def test_graphql_uses_root_base_url(self, monkeypatch) -> None:
        import asyncio

        from internship_activity_tracker.infrastructure.gitlab import network

        created_clients: list[object] = []

        class FakeClient:
            def __init__(self, *, base_url, token, auth_type, timeout, ssl):
                self.base_url = base_url
                self.token = token
                self.auth_type = auth_type
                self.timeout = timeout
                self.ssl = ssl
                created_clients.append(self)

            async def __aenter__(self):
                return self

            async def __aexit__(self, exc_type, exc, tb):
                return None

        class FakeGraphQLClient:
            def __init__(self, client):
                self.client = client

            async def execute(self, _query):
                return {
                    "currentUser": {
                        "id": "gid://gitlab/User/42",
                        "username": "jdoe",
                        "name": "John Doe",
                        "avatarUrl": "https://code.swecha.org/uploads/avatar.png",
                        "webUrl": "https://code.swecha.org/jdoe",
                        "publicEmail": "jdoe@example.com",
                        "createdAt": "2024-01-01T00:00:00Z",
                        "state": "active",
                    }
                }

        monkeypatch.setattr(network, "_run_sync", lambda coro: asyncio.run(coro))
        monkeypatch.setattr(network.glabflow, "Client", FakeClient)
        monkeypatch.setattr(network.glabflow.graphql, "GraphQLClient", FakeGraphQLClient)

        result = network.get_user_from_token(
            "https://code.swecha.org",
            "oauth-token",
            is_oauth=True,
        )

        assert result["username"] == "jdoe"
        assert len(created_clients) == 1
        # pyrefly: ignore [missing-attribute]
        assert created_clients[0].base_url == "https://code.swecha.org"
        # pyrefly: ignore [missing-attribute]
        assert created_clients[0].auth_type == "bearer"

    def test_graphql_failure_falls_back_to_rest(self, monkeypatch) -> None:
        import asyncio

        from internship_activity_tracker.infrastructure.gitlab import network

        created_clients: list[object] = []

        class FakeClient:
            def __init__(self, *, base_url, token, auth_type, timeout, ssl):
                self.base_url = base_url
                self.token = token
                self.auth_type = auth_type
                self.timeout = timeout
                self.ssl = ssl
                created_clients.append(self)

            async def __aenter__(self):
                return self

            async def __aexit__(self, exc_type, exc, tb):
                return None

            async def get(self, path):
                assert path == "/user"
                return {"id": 7, "username": "rest-user", "name": "REST User"}

        class FakeGraphQLClient:
            def __init__(self, client):
                self.client = client

            async def execute(self, _query):
                raise RuntimeError("404 Not Found")

        monkeypatch.setattr(network, "_run_sync", lambda coro: asyncio.run(coro))
        monkeypatch.setattr(network.glabflow, "Client", FakeClient)
        monkeypatch.setattr(network.glabflow.graphql, "GraphQLClient", FakeGraphQLClient)

        result = network.get_user_from_token("https://code.swecha.org", "pat-token")

        assert result["username"] == "rest-user"
        assert len(created_clients) == 2
        # pyrefly: ignore [missing-attribute]
        assert created_clients[0].base_url == "https://code.swecha.org"
        # pyrefly: ignore [missing-attribute]
        assert created_clients[1].base_url == "https://code.swecha.org/api/v4"
        # pyrefly: ignore [missing-attribute]
        assert created_clients[1].auth_type == "token"


class TestGitLabClientGraphqlInit:
    def test_ensure_graphql_client_uses_root_base_url(self, monkeypatch) -> None:
        import asyncio

        from internship_activity_tracker.infrastructure.gitlab import client as client_module

        created_clients: list[object] = []

        class FakeClient:
            def __init__(self, *, base_url, token, auth_type, concurrency, timeout, ssl, **kwargs):
                self.base_url = base_url
                self.token = token
                self.auth_type = auth_type
                self.concurrency = concurrency
                self.timeout = timeout
                self.ssl = ssl
                self.kwargs = kwargs
                created_clients.append(self)

            async def __aenter__(self):
                return self

            async def __aexit__(self, exc_type, exc, tb):
                return None

        class FakeGraphQLClient:
            def __init__(self, gl):
                self.gl = gl

            def configure_cache(self, **kwargs):
                pass

            def configure_retry(self, **kwargs):
                pass

            def configure_rate_limiting(self, **kwargs):
                pass

            def configure_tracing(self, **kwargs):
                pass

            def configure_complexity(self, **kwargs):
                pass

        gitlab_client = client_module.GitLabClient(
            "https://code.swecha.org",
            "oauth-token",
            is_oauth=True,
        )

        monkeypatch.setattr(client_module.glabflow, "Client", FakeClient)
        monkeypatch.setattr(client_module, "GlabflowGraphQLClient", FakeGraphQLClient)

        gql = asyncio.run(gitlab_client._ensure_graphql_client())
        asyncio.run(gitlab_client._shutdown())

        assert isinstance(gql, FakeGraphQLClient)
        assert len(created_clients) == 1
        # pyrefly: ignore [missing-attribute]
        assert created_clients[0].base_url == "https://code.swecha.org"
        # pyrefly: ignore [missing-attribute]
        assert created_clients[0].auth_type == "bearer"


class TestGitLabIssuesFallback:
    def test_graphql_issue_timeout_falls_back_to_rest(self, monkeypatch) -> None:
        import asyncio

        from internship_activity_tracker.infrastructure.gitlab import issues as issues_module

        class FakeIssue:
            def __init__(self, issue_id: int, project_id: int, role_name: str):
                self.id = issue_id
                self.iid = issue_id
                self.title = role_name
                self.description = ""
                self.project_id = project_id
                self.web_url = "https://example.com/issue"
                self.state = "opened"
                self.created_at = "2024-06-01T00:00:00Z"
                self.closed_at = None
                self.labels = []
                self.milestone = None
                self.total_time_spent = 0

        class FakeClient:
            async def _ensure_rest_client(self):
                return object()

        async def slow_graphql(*args, **kwargs):
            await asyncio.sleep(0.05)
            return [], {}

        async def authored(*args, **kwargs):
            return [FakeIssue(1, 101, "authored")]

        async def assigned(*args, **kwargs):
            return [FakeIssue(2, 102, "assigned")]

        monkeypatch.setattr(issues_module, "ISSUES_GRAPHQL_TIMEOUT_SECONDS", 0.01)
        monkeypatch.setattr(issues_module, "get_user_issues_graphql", slow_graphql)
        monkeypatch.setattr(issues_module, "_stream_authored_issues", authored)
        monkeypatch.setattr(issues_module, "_stream_assigned_issues", assigned)

        result, stats = asyncio.run(issues_module.get_user_issues_async(FakeClient(), 42, username="jdoe"))

        assert len(result) == 2
        assert stats == {"total": 2, "opened": 2, "closed": 0, "assigned": 1}

    def test_graphql_issue_disconnect_falls_back_to_rest(self, monkeypatch) -> None:
        import asyncio

        from internship_activity_tracker.infrastructure.gitlab import issues as issues_module

        class FakeIssue:
            def __init__(self, issue_id: int):
                self.id = issue_id
                self.iid = issue_id
                self.title = "fallback"
                self.description = ""
                self.project_id = 101
                self.web_url = "https://example.com/issue"
                self.state = "closed"
                self.created_at = "2024-06-01T00:00:00Z"
                self.closed_at = "2024-06-02T00:00:00Z"
                self.labels = []
                self.milestone = None
                self.total_time_spent = 0

        class FakeClient:
            async def _ensure_rest_client(self):
                return object()

        async def boom_graphql(*args, **kwargs):
            raise RuntimeError("Server disconnected")

        async def authored(*args, **kwargs):
            return [FakeIssue(1)]

        async def assigned(*args, **kwargs):
            return []

        monkeypatch.setattr(issues_module, "get_user_issues_graphql", boom_graphql)
        monkeypatch.setattr(issues_module, "_stream_authored_issues", authored)
        monkeypatch.setattr(issues_module, "_stream_assigned_issues", assigned)

        result, stats = asyncio.run(issues_module.get_user_issues_async(FakeClient(), 42, username="jdoe"))

        assert len(result) == 1
        assert stats == {"total": 1, "opened": 0, "closed": 1, "assigned": 0}

    def test_graphql_issue_success_bypasses_rest(self, monkeypatch) -> None:
        import asyncio

        from internship_activity_tracker.infrastructure.gitlab import issues as issues_module

        class FakeClient:
            async def _ensure_rest_client(self):
                raise AssertionError("REST fallback should not be used")

        async def graphql_ok(*args, **kwargs):
            return (
                [{"id": 1, "project_id": 101, "role": "Author"}],
                {"total": 1, "opened": 1, "closed": 0, "assigned": 0},
            )

        monkeypatch.setattr(issues_module, "get_user_issues_graphql", graphql_ok)

        result, stats = asyncio.run(issues_module.get_user_issues_async(FakeClient(), 42, username="jdoe"))

        assert result == [{"id": 1, "project_id": 101, "role": "Author"}]
        assert stats == {"total": 1, "opened": 1, "closed": 0, "assigned": 0}


class TestCandidateCommitProjects:
    def test_uses_related_projects_when_available(self) -> None:
        from internship_activity_tracker.application.compliance_service import _candidate_commit_projects

        all_projects = [
            {"id": 101, "name": "alpha"},
            {"id": 102, "name": "beta"},
            {"id": 103, "name": "gamma"},
        ]

        selected, missing, explicit = _candidate_commit_projects(
            all_projects,
            user_mrs=[{"project_id": 102}, {"project_id": 101}],
            user_issues=[{"project_id": 102}],
            raw_timelogs=[{"project_id": 103}],
        )

        assert [project["id"] for project in selected] == [102, 101, 103]
        assert missing == []
        assert explicit is False

    def test_uses_full_project_list_when_no_related_projects_exist(self) -> None:
        from internship_activity_tracker.application.compliance_service import _candidate_commit_projects

        all_projects = [{"id": 101}, {"id": 102}]

        selected, missing, explicit = _candidate_commit_projects(
            all_projects,
            user_mrs=[],
            user_issues=[],
            raw_timelogs=[],
        )

        assert selected == all_projects
        assert missing == []
        assert explicit is False

    def test_explicit_project_scope_never_expands(self) -> None:
        from internship_activity_tracker.application.compliance_service import _candidate_commit_projects

        all_projects = [{"id": 101}, {"id": 102}]

        selected, missing, explicit = _candidate_commit_projects(
            all_projects,
            project_ids=[102, 999],
        )

        assert selected == [{"id": 102}]
        assert missing == [{"id": 999}]
        assert explicit is True


class TestIdentityBuckets:
    def test_empty_user(self) -> None:
        from internship_activity_tracker.infrastructure.gitlab.commits import _build_identity_buckets

        assert _build_identity_buckets({}) == ([], [], [])

    def test_only_email(self) -> None:
        from internship_activity_tracker.infrastructure.gitlab.commits import _build_identity_buckets

        user = {"global_email": "jdoe@example.com"}
        assert _build_identity_buckets(user) == (["jdoe@example.com"], [], [])

    def test_only_username(self) -> None:
        from internship_activity_tracker.infrastructure.gitlab.commits import _build_identity_buckets

        user = {"global_username": "jdoe"}
        assert _build_identity_buckets(user) == ([], ["jdoe"], [])

    def test_email_and_username(self) -> None:
        from internship_activity_tracker.infrastructure.gitlab.commits import _build_identity_buckets

        user = {"global_email": "jdoe@example.com", "global_username": "jdoe"}
        assert _build_identity_buckets(user) == (["jdoe@example.com"], ["jdoe"], [])

    def test_all_three_buckets(self) -> None:
        from internship_activity_tracker.infrastructure.gitlab.commits import _build_identity_buckets

        user = {"global_email": "j@x.com", "global_username": "jdoe", "username": "api-jdoe"}
        assert _build_identity_buckets(user) == (["j@x.com"], ["jdoe"], ["api-jdoe"])

    def test_override_email_and_username(self) -> None:
        from internship_activity_tracker.infrastructure.gitlab.commits import _build_identity_buckets

        user = {"override_email": "o@x.com", "override_username": "ouser"}
        assert _build_identity_buckets(user) == (["o@x.com"], ["ouser"], [])

    def test_fallback_only_when_distinct(self) -> None:
        from internship_activity_tracker.infrastructure.gitlab.commits import _build_identity_buckets

        user = {"global_email": "j@x.com", "global_username": "jdoe", "username": "jdoe"}
        buckets = _build_identity_buckets(user)
        assert buckets == (["j@x.com"], ["jdoe"], [])

    def test_dedup_email_list(self) -> None:
        from internship_activity_tracker.infrastructure.gitlab.commits import _build_identity_buckets

        user = {"override_email": "same@x.com", "global_email": "same@x.com"}
        assert _build_identity_buckets(user) == (["same@x.com"], [], [])


class _MockCommit:
    def __init__(self, sha, author_email="", author_name="", **kw):
        self.id = sha
        self.author_email = author_email
        self.author_name = author_name
        self.title = kw.get("title", "fix: stuff")
        self.authored_date = kw.get("authored_date", "2024-06-15T10:00:00Z")
        self.created_at = kw.get("created_at", "2024-06-15T10:00:00Z")
        self.short_id = sha[:8] if len(sha) > 8 else sha
        self.web_url = kw.get("web_url", f"https://gitlab.com/commit/{sha}")


class TestStagedCommitFetching:
    """Tests for the staged identity-bucket commit strategy."""

    async def _run(
        self,
        monkeypatch,
        user: dict,
        projects: list[dict],
        term_to_commits: dict[str, list[_MockCommit]],
        since=None,
        until=None,
    ):
        from internship_activity_tracker.infrastructure.gitlab import commits as _commits_mod

        calls: list[tuple] = []

        async def mock_typed(client, pid, author_terms, since=None, until=None):
            calls.append((pid, list(author_terms)))
            result = []
            seen = set()
            for term in author_terms:
                for mc in term_to_commits.get(term, []):
                    if mc.id not in seen:
                        seen.add(mc.id)
                        result.append(mc)
            return result

        monkeypatch.setattr(_commits_mod, "_fetch_project_commits_typed", mock_typed)

        client = object()
        return await _commits_mod.get_user_commits_async(client, user, projects, since=since, until=until), calls

    # --- staged query logic ---

    def test_email_hit_skips_username_and_fallback(self, monkeypatch) -> None:
        import asyncio

        user = {"override_email": "j@x.com", "override_username": "jdoe", "username": "api-jdoe"}
        projects = [{"id": 1, "name_with_namespace": "test/proj"}]

        email_c = _MockCommit("aaa", author_email="j@x.com", author_name="jdoe")
        term_to_commits = {"j@x.com": [email_c], "jdoe": [], "api-jdoe": []}

        (commits, stats), calls = asyncio.run(self._run(monkeypatch, user, projects, term_to_commits))

        assert len(commits) == 1
        # Only the email bucket should have been queried
        assert len(calls) == 1
        assert calls[0] == (1, ["j@x.com"])

    def test_email_miss_username_hit_skips_fallback(self, monkeypatch) -> None:
        import asyncio

        user = {"override_email": "j@x.com", "override_username": "jdoe", "username": "api-jdoe"}
        projects = [{"id": 1, "name_with_namespace": "test/proj"}]

        username_c = _MockCommit("bbb", author_email="", author_name="jdoe")
        term_to_commits = {"j@x.com": [], "jdoe": [username_c], "api-jdoe": []}

        (commits, stats), calls = asyncio.run(self._run(monkeypatch, user, projects, term_to_commits))

        assert len(commits) == 1
        # Email and username buckets queried, but not fallback
        assert len(calls) == 2
        assert calls[0] == (1, ["j@x.com"])
        assert calls[1] == (1, ["jdoe"])

    def test_all_miss_fallback_recovers(self, monkeypatch) -> None:
        import asyncio

        user = {"override_email": "j@x.com", "override_username": "jdoe", "username": "api-jdoe"}
        projects = [{"id": 1, "name_with_namespace": "test/proj"}]

        fallback_c = _MockCommit("ccc", author_email="", author_name="jdoe")
        term_to_commits = {"j@x.com": [], "jdoe": [], "api-jdoe": [fallback_c]}

        (commits, stats), calls = asyncio.run(self._run(monkeypatch, user, projects, term_to_commits))

        assert len(commits) == 1
        assert len(calls) == 3
        assert calls[2] == (1, ["api-jdoe"])

    def test_no_identity_stages_all_empty(self, monkeypatch) -> None:
        import asyncio

        user = {}
        projects = [{"id": 1}]

        (commits, stats), calls = asyncio.run(self._run(monkeypatch, user, projects, {}))

        assert commits == []
        assert calls == []

    # --- post-filter correctness ---

    def test_post_filter_email_only(self, monkeypatch) -> None:
        import asyncio

        user = {"override_email": "j@x.com", "override_username": "jdoe"}
        projects = [{"id": 1, "name_with_namespace": "test/proj"}]

        c1 = _MockCommit("a1", author_email="j@x.com", author_name="J. Doe")
        c3 = _MockCommit("a3", author_email="nope@x.com", author_name="nobody")
        term_to_commits = {"j@x.com": [c1, c3], "jdoe": []}

        (commits, stats), calls = asyncio.run(self._run(monkeypatch, user, projects, term_to_commits))

        # Email stage ran (returned c1 + c3). Post-filter: c1 matches email, c3 matches neither.
        assert len(commits) == 1
        assert commits[0]["short_id"] == "a1"

    def test_post_filter_fallback_username_hit(self, monkeypatch) -> None:
        import asyncio

        user = {"override_email": "j@x.com", "override_username": "jdoe"}
        projects = [{"id": 1, "name_with_namespace": "test/proj"}]

        c2 = _MockCommit("b2", author_email="other@x.com", author_name="jdoe")
        # email and username buckets empty, fallback recovers
        term_to_commits = {"j@x.com": [], "jdoe": [c2]}

        (commits, stats), calls = asyncio.run(self._run(monkeypatch, user, projects, term_to_commits))

        # Email returned nothing, username stage ran and returned c2. Post-filter: c2 matches username.
        assert len(commits) == 1
        assert commits[0]["short_id"] == "b2"

    # --- dedup ---

    def test_dedup_by_sha(self, monkeypatch) -> None:
        import asyncio

        user = {"override_email": "j@x.com", "override_username": "jdoe"}
        projects = [{"id": 1, "name_with_namespace": "test/proj"}]

        same_sha = _MockCommit("dup", author_email="j@x.com", author_name="jdoe")
        term_to_commits = {"j@x.com": [same_sha], "jdoe": [same_sha]}

        (commits, stats), calls = asyncio.run(self._run(monkeypatch, user, projects, term_to_commits))

        assert len(commits) == 1  # deduped by SHA

    # --- multi-project ---

    def test_multiple_projects_promote_winning_stage(self, monkeypatch) -> None:
        import asyncio

        user = {"override_email": "j@x.com", "override_username": "jdoe"}
        projects = [
            {"id": 1, "name_with_namespace": "team/alpha"},
            {"id": 2, "name_with_namespace": "team/beta"},
        ]

        term_to_commits = {
            "j@x.com": [],
            "jdoe": [_MockCommit("c1", author_email="", author_name="jdoe")],
        }

        (commits, stats), calls = asyncio.run(self._run(monkeypatch, user, projects, term_to_commits))

        # After the first username hit, later projects prefer that winning stage first.
        assert len(calls) == 3
        assert calls[0] == (1, ["j@x.com"])
        assert calls[1] == (1, ["jdoe"])
        assert calls[2] == (2, ["jdoe"])

    # --- commit stats shape ---

    def test_commit_stats_shape(self, monkeypatch) -> None:
        import asyncio

        user = {"override_email": "j@x.com", "override_username": "jdoe"}
        projects = [{"id": 1, "name_with_namespace": "test/proj"}]

        c = _MockCommit("xyz", author_email="j@x.com")
        term_to_commits = {"j@x.com": [c]}

        (commits, stats), _calls = asyncio.run(self._run(monkeypatch, user, projects, term_to_commits))

        assert stats["total"] == 1
        assert "morning_commits" in stats
        assert "afternoon_commits" in stats

        assert len(commits) == 1
        row = commits[0]
        assert "project_name" in row
        assert "message" in row
        assert "date" in row
        assert "time" in row
        assert "slot" in row
        assert "short_id" in row
        assert "web_url" in row


class TestCorpusBaseUrl:
    def test_defaults_to_production_corpus_host(self, monkeypatch) -> None:
        from internship_activity_tracker.domain.auth import corpus_service

        monkeypatch.delenv("CORPUS_BASE_URL", raising=False)

        assert corpus_service._corpus_base_url() == "https://api.corpus.swecha.org"


class TestCorpusUuidCache:
    def test_uuid_resolution_is_reused_across_client_instances(self, monkeypatch) -> None:
        from internship_activity_tracker.infrastructure.corpus import client as corpus_client

        corpus_client._UUID_CACHE.clear()
        calls: list[str] = []

        class FakeResponse:
            def raise_for_status(self):
                return None

            def json(self):
                return {"id": "uuid-123"}

        def fake_get(url, headers=None, timeout=None, params=None):
            calls.append(url)
            return FakeResponse()

        monkeypatch.setattr(corpus_client.requests, "get", fake_get)

        c1 = corpus_client.CorpusClient("https://api.corpus.swecha.org")
        c1.token = "token"
        c2 = corpus_client.CorpusClient("https://api.corpus.swecha.org")
        c2.token = "token"

        assert c1._resolve_user_to_uuid("Alice") == "uuid-123"
        assert c2._resolve_user_to_uuid("Alice") == "uuid-123"
        assert len(calls) == 1


class TestCorpusSharedCaches:
    def test_categories_are_reused_across_client_instances(self, monkeypatch) -> None:
        from internship_activity_tracker.infrastructure.corpus import client as corpus_client

        corpus_client._CATEGORY_CACHE.clear()
        calls: list[str] = []

        class FakeResponse:
            def raise_for_status(self):
                return None

            def json(self):
                return [{"id": "1", "name": "standup"}]

        def fake_get(url, headers=None, timeout=None, params=None):
            calls.append(url)
            return FakeResponse()

        monkeypatch.setattr(corpus_client.requests, "get", fake_get)

        c1 = corpus_client.CorpusClient("https://api.corpus.swecha.org")
        c1.token = "token"
        c2 = corpus_client.CorpusClient("https://api.corpus.swecha.org")
        c2.token = "token"

        assert c1.fetch_categories() == [{"id": "1", "name": "standup"}]
        assert c2.fetch_categories() == [{"id": "1", "name": "standup"}]
        assert len(calls) == 1

    def test_records_are_reused_across_client_instances(self, monkeypatch) -> None:
        from internship_activity_tracker.infrastructure.corpus import client as corpus_client

        corpus_client._UUID_CACHE.clear()
        corpus_client._RECORDS_CACHE.clear()
        calls: list[tuple[str, dict[str, Any] | None]] = []

        class FakeResponse:
            def __init__(self, payload):
                self._payload = payload

            def raise_for_status(self):
                return None

            def json(self):
                return self._payload

        def fake_get(url, headers=None, timeout=None, params=None):
            calls.append((url, params))
            if "/users/" in url:
                return FakeResponse({"id": "uuid-123"})
            return FakeResponse({"records": [{"id": "r1", "user_id": "uuid-123", "published_date": "2024-06-15"}]})

        monkeypatch.setattr(corpus_client.requests, "get", fake_get)

        c1 = corpus_client.CorpusClient("https://api.corpus.swecha.org")
        c1.token = "token"
        c2 = corpus_client.CorpusClient("https://api.corpus.swecha.org")
        c2.token = "token"

        assert len(c1.fetch_records("Alice", start_date="2024-06-01", end_date="2024-06-30")) == 1
        assert len(c2.fetch_records("Alice", start_date="2024-06-01", end_date="2024-06-30")) == 1
        assert len(calls) == 2

    def test_contributions_are_reused_across_client_instances(self, monkeypatch) -> None:
        from internship_activity_tracker.infrastructure.corpus import client as corpus_client

        corpus_client._CONTRIBUTIONS_CACHE.clear()
        calls: list[str] = []

        class FakeResponse:
            status_code = 200

            def raise_for_status(self):
                return None

            def json(self):
                return [{"id": "a1"}]

        def fake_get(url, headers=None, timeout=None, params=None):
            calls.append(url)
            return FakeResponse()

        monkeypatch.setattr(corpus_client.requests, "get", fake_get)

        c1 = corpus_client.CorpusClient("https://api.corpus.swecha.org")
        c1.token = "token"
        c2 = corpus_client.CorpusClient("https://api.corpus.swecha.org")
        c2.token = "token"

        assert c1.fetch_user_contributions("Alice") == [{"id": "a1"}]
        assert c2.fetch_user_contributions("Alice") == [{"id": "a1"}]
        assert len(calls) == 1


class TestStandupCriteriaCache:
    def test_submission_criteria_cached_in_snapshot(self, monkeypatch) -> None:
        from threading import Lock

        from internship_activity_tracker.application import standup_service

        call_count = {"value": 0}

        def fake_resolve(_token):
            call_count["value"] += 1
            return {"standup"}, {"internship"}

        monkeypatch.setattr(standup_service, "_resolve_submission_criteria", fake_resolve)

        snapshot: dict[str, Any] = {}
        lock = Lock()

        first = standup_service._resolve_submission_criteria_cached(
            "token",
            snapshot=snapshot,
            snapshot_lock=lock,
        )
        second = standup_service._resolve_submission_criteria_cached(
            "token",
            snapshot=snapshot,
            snapshot_lock=lock,
        )

        assert first == ({"standup"}, {"internship"})
        assert second == ({"standup"}, {"internship"})
        assert call_count["value"] == 1


class TestStandupAudioCacheReuse:
    def test_load_cached_user_audios_reuses_existing_snapshot_entries(self, monkeypatch) -> None:
        from threading import Lock

        from internship_activity_tracker.application import standup_service

        class Actor:
            id = 1
            role = "admin"
            team_id = None
            batch_id = None
            mentor_batches = []

        class UserObj:
            def __init__(self, username: str):
                self.corpus_username = username

        actor = Actor()
        users = [UserObj("alice"), UserObj("bob")]
        calls: list[str] = []

        monkeypatch.setattr(
            standup_service,
            "_accessible_users",
            lambda session, actor, interns_only=True: users,
        )

        def fake_fetch(_token, username):
            calls.append(username)
            return ([{"id": username}], None)

        monkeypatch.setattr(
            standup_service,
            "_fetch_normalized_user_audios_result",
            fake_fetch,
        )

        snapshot: dict[str, Any] = {}
        lock = Lock()

        _, _, first_stats = standup_service._load_cached_user_audios(
            # pyrefly: ignore [bad-argument-type]
            object(),
            # pyrefly: ignore [bad-argument-type]
            actor,
            "token",
            # pyrefly: ignore [bad-argument-type]
            users,
            snapshot=snapshot,
            snapshot_lock=lock,
        )
        _, _, second_stats = standup_service._load_cached_user_audios(
            # pyrefly: ignore [bad-argument-type]
            object(),
            # pyrefly: ignore [bad-argument-type]
            actor,
            "token",
            # pyrefly: ignore [bad-argument-type]
            users,
            snapshot=snapshot,
            snapshot_lock=lock,
        )

        assert calls == ["alice", "bob"]
        assert first_stats["fetched_count"] == 2
        assert first_stats["reused_count"] == 0
        assert second_stats["fetched_count"] == 0
        assert second_stats["reused_count"] == 2

    def test_load_cached_user_audios_uses_precomputed_scope_users(self, monkeypatch) -> None:
        from threading import Lock

        from internship_activity_tracker.application import standup_service

        class Actor:
            id = 1
            role = "admin"
            team_id = None
            batch_id = None
            mentor_batches = []

        class UserObj:
            def __init__(self, username: str):
                self.corpus_username = username

        actor = Actor()
        users = [UserObj("alice")]

        def fail_accessible_users(*args, **kwargs):
            raise AssertionError("_accessible_users should not be called when scope_users is provided")

        monkeypatch.setattr(standup_service, "_accessible_users", fail_accessible_users)
        monkeypatch.setattr(
            standup_service,
            "_fetch_normalized_user_audios_result",
            lambda _token, username: ([{"id": username}], None),
        )

        _, _, stats = standup_service._load_cached_user_audios(
            # pyrefly: ignore [bad-argument-type]
            object(),
            # pyrefly: ignore [bad-argument-type]
            actor,
            "token",
            # pyrefly: ignore [bad-argument-type]
            users,
            # pyrefly: ignore [bad-argument-type]
            scope_users=users,
            snapshot={},
            snapshot_lock=Lock(),
        )

        assert stats["fetched_count"] == 1


# ── gql.stream() pagination regression tests ──


class TestIssueStreamPagination:
    """Regression tests for gql.stream() pagination in issues.get_user_issues_graphql."""

    @staticmethod
    def _make_issue_node(gid, iid, project_id=100, state="opened"):
        return {
            "id": f"gid://gitlab/Issue/{gid}",
            "iid": iid,
            "title": f"Issue {gid}",
            "description": f"Desc {gid}",
            "state": state,
            "webUrl": f"https://example.com/{gid}",
            "createdAt": "2024-06-01T00:00:00Z",
            "closedAt": None if state == "opened" else "2024-06-05T00:00:00Z",
            "totalTimeSpent": 0,
            "projectId": f"gid://gitlab/Project/{project_id}",
            "labels": {"nodes": []},
            "milestone": None,
            "timelogs": {"nodes": []},
        }

    @staticmethod
    def _make_client(authored_nodes=None, assigned_nodes=None):
        class FakeStream:
            def __init__(self):
                self.authored = authored_nodes or []
                self.assigned = assigned_nodes or []
                self.calls = []

            async def stream(self, query, *, connection_path, variables, page_size=100):
                self.calls.append(
                    {
                        "query": query[:60],
                        "connection_path": connection_path,
                        "variables": variables,
                        "page_size": page_size,
                    }
                )
                src = self.authored if "Authored" in query else self.assigned
                for node in src:
                    yield node

            def configure_cache(self, **kwargs):
                pass

            def configure_retry(self, **kwargs):
                pass

            def configure_rate_limiting(self, **kwargs):
                pass

            def configure_tracing(self, **kwargs):
                pass

            def configure_complexity(self, **kwargs):
                pass

        class FakeClient:
            def __init__(self):
                self._gql = FakeStream()

            async def _ensure_graphql_client(self):
                return self._gql

        client = FakeClient()
        return client, client._gql

    def test_calls_stream_with_correct_args(self):
        import asyncio

        from internship_activity_tracker.infrastructure.gitlab.issues import (
            get_user_issues_graphql,
        )

        client, gql = self._make_client()
        asyncio.run(get_user_issues_graphql(client, "jdoe"))

        assert len(gql.calls) == 2
        for call in gql.calls:
            assert call["connection_path"] == ["issues"]
            assert call["variables"] == {"username": "jdoe"}
            assert call["page_size"] == 100

    def test_merges_authored_and_assigned(self):
        import asyncio

        from internship_activity_tracker.infrastructure.gitlab.issues import (
            get_user_issues_graphql,
        )

        n1 = self._make_issue_node(1, 1)
        n2 = self._make_issue_node(2, 2)
        client, _ = self._make_client([n1], [n2])

        issues, stats = asyncio.run(get_user_issues_graphql(client, "jdoe"))

        assert len(issues) == 2
        assert stats["total"] == 2
        assert stats["assigned"] == 1
        assert stats["opened"] == 2
        assert {i["role"] for i in issues} == {"Author", "Assigned"}

    def test_dedup_same_issue_in_both(self):
        import asyncio

        from internship_activity_tracker.infrastructure.gitlab.issues import (
            get_user_issues_graphql,
        )

        n = self._make_issue_node(1, 1)
        client, _ = self._make_client([n], [n])

        issues, stats = asyncio.run(get_user_issues_graphql(client, "jdoe"))

        assert len(issues) == 1
        assert issues[0]["role"] == "Authored & Assigned"
        assert stats["total"] == 1
        assert stats["assigned"] == 1

    def test_empty_graphql_response(self):
        import asyncio

        from internship_activity_tracker.infrastructure.gitlab.issues import (
            get_user_issues_graphql,
        )

        client, _ = self._make_client()
        issues, stats = asyncio.run(get_user_issues_graphql(client, "jdoe"))

        assert issues == []
        assert stats == {"total": 0, "opened": 0, "closed": 0, "assigned": 0}

    def test_project_id_filter(self):
        import asyncio

        from internship_activity_tracker.infrastructure.gitlab.issues import (
            get_user_issues_graphql,
        )

        authored = [
            self._make_issue_node(1, 1, project_id=100),
            self._make_issue_node(2, 2, project_id=200),
        ]
        client, _ = self._make_client(authored_nodes=authored)

        issues, stats = asyncio.run(get_user_issues_graphql(client, "jdoe", project_ids=[100]))

        assert len(issues) == 1
        assert issues[0]["project_id"] == 100
        assert stats["total"] == 1

    def test_tracks_closed_issues(self):
        import asyncio

        from internship_activity_tracker.infrastructure.gitlab.issues import (
            get_user_issues_graphql,
        )

        authored = [self._make_issue_node(1, 1, state="closed")]
        assigned = [self._make_issue_node(2, 2, state="opened")]
        client, _ = self._make_client(authored, assigned)

        _, stats = asyncio.run(get_user_issues_graphql(client, "jdoe"))

        assert stats["opened"] == 1
        assert stats["closed"] == 1
        assert stats["total"] == 2


class TestMergeRequestStreamPagination:
    """Regression tests for gql.stream() pagination in merge_requests.get_user_mrs_graphql."""

    @staticmethod
    def _make_mr_node(gid, iid, project_id=10, state="opened"):
        return {
            "id": f"gid://gitlab/MergeRequest/{gid}",
            "iid": iid,
            "title": f"MR {gid}",
            "description": f"Desc {gid}",
            "state": state,
            "webUrl": f"https://example.com/{gid}",
            "createdAt": "2024-06-01T00:00:00Z",
            "mergedAt": None if state != "merged" else "2024-06-10T00:00:00Z",
            "closedAt": None if state != "closed" else "2024-06-10T00:00:00Z",
            "updatedAt": "2024-06-02T00:00:00Z",
            "totalTimeSpent": 0,
            "upvotes": 0,
            "userNotesCount": 0,
            "headPipeline": None,
            "commits": {"nodes": []},
            "timelogs": {"nodes": []},
            "project": {
                "id": f"gid://gitlab/Project/{project_id}",
                "fullPath": "group/project",
            },
            "author": {"username": "jdoe", "name": "jdoe"},
        }

    @staticmethod
    def _make_client(authored_nodes=None, assigned_nodes=None):
        class FakeStream:
            def __init__(self):
                self.authored = authored_nodes or []
                self.assigned = assigned_nodes or []
                self.calls = []

            async def stream(self, query, *, connection_path, variables, page_size=100):
                self.calls.append(
                    {
                        "query": query[:60],
                        "connection_path": connection_path,
                        "variables": variables,
                        "page_size": page_size,
                    }
                )
                src = self.authored if "Authored" in query else self.assigned
                for node in src:
                    yield node

            def configure_cache(self, **kwargs):
                pass

            def configure_retry(self, **kwargs):
                pass

            def configure_rate_limiting(self, **kwargs):
                pass

            def configure_tracing(self, **kwargs):
                pass

            def configure_complexity(self, **kwargs):
                pass

        class FakeClient:
            def __init__(self):
                self._gql = FakeStream()

            async def _ensure_graphql_client(self):
                return self._gql

        client = FakeClient()
        return client, client._gql

    def test_calls_stream_with_correct_connection_paths(self):
        import asyncio

        from internship_activity_tracker.infrastructure.gitlab.merge_requests import (
            get_user_mrs_graphql,
        )

        client, gql = self._make_client()
        asyncio.run(get_user_mrs_graphql(client, "jdoe"))

        assert len(gql.calls) == 2
        paths = {tuple(c["connection_path"]) for c in gql.calls}
        assert ("user", "authoredMergeRequests") in paths
        assert ("user", "assignedMergeRequests") in paths
        for call in gql.calls:
            assert call["variables"] == {"username": "jdoe"}
            assert call["page_size"] == 100

    def test_merges_authored_and_assigned_mrs(self):
        import asyncio

        from internship_activity_tracker.infrastructure.gitlab.merge_requests import (
            get_user_mrs_graphql,
        )

        n1 = self._make_mr_node(1, 1)
        n2 = self._make_mr_node(2, 2)
        client, _ = self._make_client([n1], [n2])

        mrs, stats = asyncio.run(get_user_mrs_graphql(client, "jdoe"))

        assert len(mrs) == 2
        assert stats["total"] == 2
        assert stats["assigned"] == 1
        assert {m["role"] for m in mrs} == {"Authored", "Assigned"}

    def test_dedup_same_mr_in_both(self):
        import asyncio

        from internship_activity_tracker.infrastructure.gitlab.merge_requests import (
            get_user_mrs_graphql,
        )

        n = self._make_mr_node(1, 1)
        client, _ = self._make_client([n], [n])

        mrs, stats = asyncio.run(get_user_mrs_graphql(client, "jdoe"))

        assert len(mrs) == 1
        assert mrs[0]["role"] == "Authored & Assigned"
        assert stats["total"] == 1
        assert stats["assigned"] == 1

    def test_tracks_mr_states(self):
        import asyncio

        from internship_activity_tracker.infrastructure.gitlab.merge_requests import (
            get_user_mrs_graphql,
        )

        authored = [
            self._make_mr_node(1, 1, state="merged"),
            self._make_mr_node(2, 2, state="closed"),
            self._make_mr_node(3, 3, state="opened"),
        ]
        client, _ = self._make_client(authored_nodes=authored)

        _, stats = asyncio.run(get_user_mrs_graphql(client, "jdoe"))

        assert stats["total"] == 3
        assert stats["merged"] == 1
        assert stats["closed"] == 1
        assert stats["opened"] == 1
        assert stats["pending"] == 1

    def test_empty_graphql_response(self):
        import asyncio

        from internship_activity_tracker.infrastructure.gitlab.merge_requests import (
            get_user_mrs_graphql,
        )

        client, _ = self._make_client()
        mrs, stats = asyncio.run(get_user_mrs_graphql(client, "jdoe"))

        assert mrs == []
        expected = {"total": 0, "merged": 0, "closed": 0, "opened": 0, "pending": 0, "assigned": 0}
        assert stats == expected


class TestUsersBulkStreamPagination:
    """Regression tests for gql.stream() pagination in users.resolve_users_bulk_async."""

    @staticmethod
    def _make_user_node(gid, username):
        return {
            "id": f"gid://gitlab/User/{gid}",
            "username": username,
            "name": username,
            "avatarUrl": None,
            "webUrl": f"https://example.com/{username}",
            "publicEmail": None,
            "createdAt": "2024-01-01T00:00:00Z",
            "state": "active",
        }

    @staticmethod
    def _make_client(users_nodes=None):
        class FakeStream:
            def __init__(self):
                self.nodes = users_nodes or []
                self.calls = []

            async def stream(self, query, *, connection_path, variables, page_size=100):
                self.calls.append(
                    {
                        "query": query[:60],
                        "connection_path": connection_path,
                        "variables": variables,
                        "page_size": page_size,
                    }
                )
                for node in self.nodes:
                    yield node

            def configure_cache(self, **kwargs):
                pass

            def configure_retry(self, **kwargs):
                pass

            def configure_rate_limiting(self, **kwargs):
                pass

            def configure_tracing(self, **kwargs):
                pass

            def configure_complexity(self, **kwargs):
                pass

        class FakeClient:
            def __init__(self):
                self._gql = FakeStream()

            async def _ensure_graphql_client(self):
                return self._gql

        client = FakeClient()
        return client, client._gql

    def test_calls_stream_with_correct_args(self):
        import asyncio

        from internship_activity_tracker.infrastructure.gitlab.users import (
            resolve_users_bulk_async,
        )

        client, gql = self._make_client()
        asyncio.run(resolve_users_bulk_async(client, ["jdoe"]))

        assert len(gql.calls) == 1
        call = gql.calls[0]
        assert call["connection_path"] == ["users"]
        assert call["variables"] == {"usernames": ["jdoe"]}
        assert call["page_size"] == 100

    def test_resolves_usernames(self):
        import asyncio

        from internship_activity_tracker.infrastructure.gitlab.users import (
            resolve_users_bulk_async,
        )

        nodes = [
            self._make_user_node(1, "jdoe"),
            self._make_user_node(2, "alice"),
        ]
        client, _ = self._make_client(nodes)

        result = asyncio.run(resolve_users_bulk_async(client, ["jdoe", "alice"]))

        assert len(result) == 2
        assert result["jdoe"]["id"] == 1
        assert result["alice"]["id"] == 2

    def test_skips_graphql_when_usernames_empty(self):
        import asyncio

        from internship_activity_tracker.infrastructure.gitlab.users import (
            resolve_users_bulk_async,
        )

        client, gql = self._make_client()
        result = asyncio.run(resolve_users_bulk_async(client, []))

        assert result == {}
        assert len(gql.calls) == 0

    def test_empty_graphql_response(self):
        import asyncio

        from internship_activity_tracker.infrastructure.gitlab.users import (
            resolve_users_bulk_async,
        )

        client, _ = self._make_client()
        result = asyncio.run(resolve_users_bulk_async(client, ["nobody"]))

        assert result == {}

    def test_uses_lowercase_key(self):
        import asyncio

        from internship_activity_tracker.infrastructure.gitlab.users import (
            resolve_users_bulk_async,
        )

        nodes = [self._make_user_node(1, "John.Doe")]
        client, _ = self._make_client(nodes)

        result = asyncio.run(resolve_users_bulk_async(client, ["John.Doe"]))

        assert "john.doe" in result
        assert result["john.doe"]["username"] == "John.Doe"


class TestCommitsStreamPagination:
    """Regression tests for gql.stream() pagination in commits.get_user_commits_from_mrs_async."""

    def _make_commit_node(self, sha, authored_date="2024-06-15T10:00:00Z"):
        return {
            "sha": sha,
            "title": f"commit {sha[:6]}",
            "authorName": "John Doe",
            "authorEmail": "jdoe@example.com",
            "authoredDate": authored_date,
            "webUrl": f"https://example.com/commit/{sha}",
        }

    def _make_mr(self, iid, n_commits=5, project_path="group/project", role="Authored"):
        return {
            "iid": iid,
            "project_path": project_path,
            "role": role,
            "_commit_nodes": [self._make_commit_node(f"sha{iid}_{j}") for j in range(n_commits)],
        }

    def _make_client(self, stream_nodes=None):
        class FakeStream:
            def __init__(self):
                self.nodes = stream_nodes or []
                self.calls = []

            async def stream(self, query, *, connection_path, variables, page_size=100):
                self.calls.append(
                    {
                        "query": query[:60],
                        "connection_path": connection_path,
                        "variables": variables,
                        "page_size": page_size,
                    }
                )
                for node in self.nodes:
                    yield node

            def configure_cache(self, **kwargs):
                pass

            def configure_retry(self, **kwargs):
                pass

            def configure_rate_limiting(self, **kwargs):
                pass

            def configure_tracing(self, **kwargs):
                pass

            def configure_complexity(self, **kwargs):
                pass

        class FakeClient:
            def __init__(self):
                self._gql = FakeStream()

            async def _ensure_graphql_client(self):
                return self._gql

        client = FakeClient()
        return client, client._gql

    def test_empty_mrs_list(self):
        import asyncio

        from internship_activity_tracker.infrastructure.gitlab.commits import (
            get_user_commits_from_mrs_async,
        )

        client, gql = self._make_client()
        commits, stats = asyncio.run(get_user_commits_from_mrs_async(client, []))

        assert commits == []
        assert stats["total"] == 0
        assert len(gql.calls) == 0

    def test_all_inline_mrs_no_truncated(self):
        import asyncio

        from internship_activity_tracker.infrastructure.gitlab.commits import (
            get_user_commits_from_mrs_async,
        )

        mrs = [self._make_mr(1, n_commits=5), self._make_mr(2, n_commits=3)]
        client, gql = self._make_client()

        commits, stats = asyncio.run(get_user_commits_from_mrs_async(client, mrs))

        assert len(commits) == 8
        assert stats["total"] == 8
        assert len(gql.calls) == 0

    def test_truncated_mr_calls_stream_with_correct_args(self):
        import asyncio

        from internship_activity_tracker.infrastructure.gitlab.commits import (
            get_user_commits_from_mrs_async,
        )

        mr = self._make_mr(1, n_commits=100)
        stream_nodes = [
            self._make_commit_node("extra1"),
            self._make_commit_node("extra2"),
        ]
        client, gql = self._make_client(stream_nodes)

        commits, stats = asyncio.run(get_user_commits_from_mrs_async(client, [mr]))

        assert len(gql.calls) == 1
        call = gql.calls[0]
        assert call["connection_path"] == [
            "project",
            "mergeRequest",
            "commitsWithoutMergeCommits",
        ]
        assert call["variables"] == {"fullPath": "group/project", "iid": "1"}
        assert call["page_size"] == 50
        # stream() output replaces the inline 100 truncated nodes
        assert len(commits) == 2
        assert stats["total"] == 2

    def test_dedup_across_inline_and_truncated_mrs(self):
        import asyncio

        from internship_activity_tracker.infrastructure.gitlab.commits import (
            get_user_commits_from_mrs_async,
        )

        inline_mr = self._make_mr(1, n_commits=5)
        truncated_mr = self._make_mr(2, n_commits=100)
        # Stream returns a node with same sha as inline MR's first commit
        dup_node = self._make_commit_node("sha1_0")
        client, gql = self._make_client([dup_node])

        commits, stats = asyncio.run(get_user_commits_from_mrs_async(client, [inline_mr, truncated_mr]))

        # 5 from inline MR + 0 from stream (sha already seen) = 5
        assert len(commits) == 5
        assert stats["total"] == 5

    def test_stream_failure_falls_back_to_inline(self):
        import asyncio

        from internship_activity_tracker.infrastructure.gitlab.commits import (
            get_user_commits_from_mrs_async,
        )

        class BrokenStream:
            calls = []

            async def stream(self, query, *, connection_path, variables, page_size=100):
                self.calls.append(
                    {
                        "query": query[:60],
                        "connection_path": connection_path,
                        "variables": variables,
                        "page_size": page_size,
                    }
                )
                if False:
                    yield
                raise RuntimeError("GraphQL down")

            def configure_cache(self, **kwargs):
                pass

            def configure_retry(self, **kwargs):
                pass

            def configure_rate_limiting(self, **kwargs):
                pass

            def configure_tracing(self, **kwargs):
                pass

            def configure_complexity(self, **kwargs):
                pass

        class FakeClient:
            def __init__(self):
                self._gql = BrokenStream()

            async def _ensure_graphql_client(self):
                return self._gql

        mr = self._make_mr(1, n_commits=100)
        client = FakeClient()

        commits, stats = asyncio.run(get_user_commits_from_mrs_async(client, [mr]))

        assert len(commits) == 100  # fell back to inline data
        assert stats["total"] == 100
        assert len(BrokenStream.calls) == 1

    def test_mixed_inline_and_truncated(self):
        import asyncio

        from internship_activity_tracker.infrastructure.gitlab.commits import (
            get_user_commits_from_mrs_async,
        )

        inline_mr = self._make_mr(1, n_commits=3)
        truncated_mr = self._make_mr(2, n_commits=100)
        mrs = [inline_mr, truncated_mr]

        stream_nodes = [
            self._make_commit_node("extra1"),
            self._make_commit_node("extra2"),
        ]
        client, gql = self._make_client(stream_nodes)

        commits, stats = asyncio.run(get_user_commits_from_mrs_async(client, mrs))

        # stream() output replaces truncated MR's inline data
        assert len(commits) == 5  # 3 from inline MR + 2 from stream
        assert stats["total"] == 5
        assert len(gql.calls) == 1

    def test_non_authored_mrs_skipped(self):
        import asyncio

        from internship_activity_tracker.infrastructure.gitlab.commits import (
            get_user_commits_from_mrs_async,
        )

        mr = self._make_mr(1, n_commits=5, role="Assigned")
        client, gql = self._make_client()

        commits, stats = asyncio.run(get_user_commits_from_mrs_async(client, [mr]))

        assert commits == []
        assert stats["total"] == 0
        assert len(gql.calls) == 0


class TestBatchReadmeCompliance:
    def test_batch_readme_compliance_success(self, monkeypatch):
        import threading

        from internship_activity_tracker.application import compliance_service
        from internship_activity_tracker.infrastructure.models import User

        class DummySession:
            def __init__(self):
                self.readme_compliance_cache = {}
                self.readme_compliance_cache_lock = threading.Lock()

        # Mock list_batch_users to return three interns
        mock_interns = [
            {"id": 1, "name": "Alice", "gitlab_username": "alice_gl", "role": "intern"},
            {"id": 2, "name": "Bob", "gitlab_username": "bob_gl", "role": "intern"},
            {"id": 3, "name": "Carol", "gitlab_username": "", "role": "intern"},  # Empty gitlab_username
            {
                "id": 4,
                "name": "Dave Mentor",
                "gitlab_username": "dave_mentor",
                "role": "mentor",
            },  # Non-intern should be filtered out
        ]
        monkeypatch.setattr(
            "internship_activity_tracker.application.batch_service.list_batch_users",
            lambda _session, _actor, _batch_id: mock_interns,
        )

        # Mock check_profile_readme to return exists=True for alice, exists=False for bob
        def mock_check_readme(_client, username):
            if username == "alice_gl":
                return {"exists": True, "url": "https://gitlab.com/alice_gl/alice_gl/-/blob/main/README.md"}
            return {"exists": False}

        monkeypatch.setattr(compliance_service.profile_service, "check_profile_readme", mock_check_readme)

        actor = User(id=10, name="Mentor User", role="mentor")
        session_data = DummySession()

        # 1. First request should fetch from GitLab and populate cache
        result = compliance_service.get_batch_readme_compliance(
            session=None, actor=actor, client=None, batch_id=101, browser_session=session_data, refresh=False
        )

        assert result["total"] == 3
        assert result["completed"] == 1
        assert result["percentage"] == 33.33

        # Verify interns details
        interns_results = {item["name"]: item for item in result["interns"]}
        assert interns_results["Alice"]["exists"] is True
        assert interns_results["Alice"]["url"] == "https://gitlab.com/alice_gl/alice_gl/-/blob/main/README.md"
        assert interns_results["Alice"]["docs_url"] is None

        assert interns_results["Bob"]["exists"] is False
        assert interns_results["Bob"]["url"] is None
        assert interns_results["Bob"]["docs_url"] == "https://docs.gitlab.com/ee/user/profile/#add-a-profile-readme"

        assert interns_results["Carol"]["exists"] is False
        assert interns_results["Carol"]["url"] is None
        assert interns_results["Carol"]["docs_url"] == "https://docs.gitlab.com/ee/user/profile/#add-a-profile-readme"

        # Verify cache is populated
        assert 101 in session_data.readme_compliance_cache
        assert session_data.readme_compliance_cache[101] == result

        # 2. Second request should reuse cache (even if we change the mock)
        monkeypatch.setattr(
            compliance_service.profile_service, "check_profile_readme", lambda _client, username: {"exists": True}
        )

        result_cached = compliance_service.get_batch_readme_compliance(
            session=None, actor=actor, client=None, batch_id=101, browser_session=session_data, refresh=False
        )
        assert result_cached["completed"] == 1  # Should still be 1 because it's cached!

        # 3. Request with refresh=True should invalidate cache and fetch fresh
        result_refreshed = compliance_service.get_batch_readme_compliance(
            session=None, actor=actor, client=None, batch_id=101, browser_session=session_data, refresh=True
        )
        assert result_refreshed["completed"] == 2  # Alice and Bob both now return exists=True in the new mock

    def test_batch_readme_compliance_failures_handled(self, monkeypatch):
        from internship_activity_tracker.application import compliance_service
        from internship_activity_tracker.infrastructure.models import User

        mock_interns = [
            {"id": 1, "name": "Alice", "gitlab_username": "alice_gl", "role": "intern"},
        ]
        monkeypatch.setattr(
            "internship_activity_tracker.application.batch_service.list_batch_users",
            lambda _session, _actor, _batch_id: mock_interns,
        )

        # Mock check_profile_readme to raise exception (representing network timeout/failure)
        def mock_check_readme_raise(_client, username):
            raise TimeoutError("GitLab timed out!")

        monkeypatch.setattr(compliance_service.profile_service, "check_profile_readme", mock_check_readme_raise)

        actor = User(id=10, name="Mentor User", role="mentor")
        result = compliance_service.get_batch_readme_compliance(
            session=None, actor=actor, client=None, batch_id=102, browser_session=None, refresh=False
        )

        # The function should gracefully handle the exception and mark exists: False
        assert result["total"] == 1
        assert result["completed"] == 0
        assert result["percentage"] == 0.0
        assert result["interns"][0]["exists"] is False
