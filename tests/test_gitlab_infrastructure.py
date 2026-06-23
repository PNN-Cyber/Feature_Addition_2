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


class TestTimelogQueryBuilder:
    def test_global_timelog_query_includes_issue_and_merge_request_fields(self) -> None:
        from internship_activity_tracker.infrastructure.gitlab.timelogs import (
            _build_global_timelogs_query,
        )

        query = str(
            _build_global_timelogs_query(
                "2024-06-01",
                "2024-06-30",
                "jdoe",
            )
        )

        assert "globalTimelogs" in query
        assert "issue" in query
        assert "mergeRequest" in query
        assert "projectId" in query
        assert "fullPath" in query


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
        assert parse_gid({"gid": "gid://gitlab/User/1"}) is None
        assert parse_gid(12.34) is None


class TestComplianceService:
    def test_get_user_commits_uses_cached_payload(self) -> None:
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
        from app.session_store import SessionData
        from internship_activity_tracker.application import compliance_service

        profile_result = {
            "username": "jdoe",
            "status": "Success",
            "error": None,
            "data": {
                "user": {"username": "jdoe"},
                "projects": {"all": [{"id": 1}]},
                "commits": [{"short_id": "abc123"}],
                "commit_stats": {"total": 1},
            },
        }

        monkeypatch.setattr(
            compliance_service.batch_engine,
            "process_single_user",
            lambda *_args, **_kwargs: profile_result,
        )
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
            object(),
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

    def test_get_user_detail_skips_corpus_files_without_token(self, monkeypatch) -> None:
        from internship_activity_tracker.application import compliance_service

        profile_result = {
            "username": "jdoe",
            "status": "Success",
            "error": None,
            "data": {
                "user": {"username": "jdoe"},
                "projects": {"all": []},
                "commits": [],
                "commit_stats": {},
            },
        }

        monkeypatch.setattr(
            compliance_service.batch_engine,
            "process_single_user",
            lambda *_args, **_kwargs: profile_result,
        )
        monkeypatch.setattr(
            compliance_service.profile_service,
            "check_profile_readme",
            lambda _client, _username: {"exists": False},
        )

        result = compliance_service.get_user_detail(object(), "jdoe")

        assert result["profile"]["data"]["profile_readme"] == {"exists": False}
        assert "corpus_files" not in result["profile"]["data"]


class TestGetUserFromToken:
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
        assert created_clients[0].base_url == "https://code.swecha.org"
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
        assert created_clients[0].base_url == "https://code.swecha.org"
        assert created_clients[1].base_url == "https://code.swecha.org/api/v4"
        assert created_clients[1].auth_type == "token"


class TestFetchUserTimelogsGraphql:
    def test_normalizes_issue_and_merge_request_parent_fields(self) -> None:
        import asyncio
        from datetime import date

        from internship_activity_tracker.infrastructure.gitlab.timelogs import (
            fetch_user_timelogs_graphql,
        )

        class DummyGraphQLClient:
            async def execute(self, _query, _variables):
                return {
                    "globalTimelogs": {
                        "nodes": [
                            {
                                "duration": 1800,
                                "createdAt": "2024-06-15T10:00:00Z",
                                "spentAt": "2024-06-15T10:00:00Z",
                                "summary": "Worked on issue and MR",
                                "project": {"id": "gid://gitlab/Project/50"},
                                "issue": {
                                    "id": "gid://gitlab/Issue/11",
                                    "iid": 3,
                                    "title": "Issue title",
                                    "state": "closed",
                                    "projectId": "gid://gitlab/Project/50",
                                },
                                "mergeRequest": {
                                    "id": "gid://gitlab/MergeRequest/12",
                                    "iid": 4,
                                    "title": "MR title",
                                    "state": "merged",
                                    "project": {
                                        "id": "gid://gitlab/Project/50",
                                        "fullPath": "group/project",
                                    },
                                },
                            }
                        ],
                        "pageInfo": {"hasNextPage": False, "endCursor": None},
                    }
                }

        class DummyClient:
            async def _ensure_graphql_client(self):
                return DummyGraphQLClient()

        result = asyncio.run(
            fetch_user_timelogs_graphql(
                DummyClient(),
                "jdoe",
                date(2024, 6, 1),
                date(2024, 6, 30),
            )
        )

        assert len(result) == 1
        row = result[0]
        assert row["issue_id"] == 11
        assert row["issue_iid"] == 3
        assert row["merge_request_id"] == 12
        assert row["merge_request_iid"] == 4
        assert row["project_id"] == 50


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
        assert created_clients[0].base_url == "https://code.swecha.org"
        assert created_clients[0].auth_type == "bearer"


class TestCorpusBaseUrl:
    def test_defaults_to_production_corpus_host(self, monkeypatch) -> None:
        from internship_activity_tracker.domain.auth import corpus_service

        monkeypatch.delenv("CORPUS_BASE_URL", raising=False)

        assert corpus_service._corpus_base_url() == "https://api.corpus.swecha.org"
