"""Tests for batch performance CSV export (unit tests, no external deps)."""

from __future__ import annotations

import csv
import io
from datetime import date
from unittest.mock import MagicMock, patch

# Force the batch module to be available for mock patching
import internship_activity_tracker.infrastructure.gitlab.batch  # noqa: F401
from internship_activity_tracker.infrastructure.models import Batch
from internship_activity_tracker.services.batch.performance_export_service import (
    _count_corpus_audio_contributions,
    _generate_date_keys,
    _normalize_username,
    _parse_iso_date,
    _resolve_date_range,
    export_batch_performance_csv,
)

# ── Helper unit tests ───────────────────────────────────────────────


class TestNormalizeUsername:
    def test_strips_and_lowers(self) -> None:
        assert _normalize_username("  Alice  ") == "alice"

    def test_returns_empty_for_none(self) -> None:
        assert _normalize_username(None) == ""

    def test_returns_empty_for_empty(self) -> None:
        assert _normalize_username("") == ""


class TestParseIsoDate:
    def test_valid_date(self) -> None:
        assert _parse_iso_date("2025-06-15") == date(2025, 6, 15)

    def test_truncates_time_part(self) -> None:
        assert _parse_iso_date("2025-06-15T12:34:56") == date(2025, 6, 15)

    def test_returns_none_for_none(self) -> None:
        assert _parse_iso_date(None) is None

    def test_returns_none_for_garbage(self) -> None:
        assert _parse_iso_date("not-a-date") is None

    def test_returns_none_for_empty(self) -> None:
        assert _parse_iso_date("") is None


class TestGenerateDateKeys:
    def test_single_day(self) -> None:
        keys = _generate_date_keys(date(2025, 6, 1), date(2025, 6, 1))
        assert keys == ["2025-06-01"]

    def test_multi_day_range(self) -> None:
        keys = _generate_date_keys(date(2025, 6, 1), date(2025, 6, 3))
        assert keys == ["2025-06-01", "2025-06-02", "2025-06-03"]

    def test_reversed_range_is_empty(self) -> None:
        keys = _generate_date_keys(date(2025, 6, 5), date(2025, 6, 3))
        assert keys == []


class TestResolveDateRange:
    def test_uses_provided_since_until(self) -> None:
        start, end = _resolve_date_range("2025-01-01", "2025-06-30", "2025-03-01", "2025-03-15")
        assert start == date(2025, 3, 1)
        assert end == date(2025, 3, 15)

    def test_falls_back_to_batch_dates(self) -> None:
        start, end = _resolve_date_range("2025-01-01", "2025-06-30", None, None)
        assert start == date(2025, 1, 1)
        assert end == date(2025, 6, 30)

    def test_defaults_to_last_30_days_when_no_dates(self) -> None:
        today = date(2025, 7, 1)
        start, end = _resolve_date_range(None, None, None, None, today=today)
        assert start == date(2025, 6, 1)
        assert end == date(2025, 7, 1)

    def test_swaps_when_start_gt_end(self) -> None:
        start, end = _resolve_date_range(None, None, "2025-06-30", "2025-06-01")
        assert start == date(2025, 6, 1)
        assert end == date(2025, 6, 30)

    def test_partial_provided_since_uses_batch_end(self) -> None:
        start, end = _resolve_date_range("2025-01-01", "2025-06-30", "2025-03-01", None)
        assert start == date(2025, 3, 1)
        assert end == date(2025, 6, 30)

    def test_partial_provided_until_uses_batch_start(self) -> None:
        start, end = _resolve_date_range("2025-01-01", "2025-06-30", None, "2025-03-15")
        assert start == date(2025, 1, 1)
        assert end == date(2025, 3, 15)


# ── Corpus audio helper tests ───────────────────────────────────────


class TestCountCorpusAudioContributions:
    def test_returns_zero_for_empty_username(self) -> None:
        assert _count_corpus_audio_contributions("token", "") == 0

    def test_returns_count_on_success(self) -> None:
        with patch("internship_activity_tracker.services.batch.performance_export_service.CorpusClient") as MockClient:
            instance = MockClient.return_value
            instance.fetch_user_contributions.return_value = [{"id": 1}, {"id": 2}]
            result = _count_corpus_audio_contributions("token", "alice")
            assert result == 2
            instance.fetch_user_contributions.assert_called_once_with("alice", media_type="audio")

    def test_returns_zero_on_exception(self) -> None:
        with patch("internship_activity_tracker.services.batch.performance_export_service.CorpusClient") as MockClient:
            instance = MockClient.return_value
            instance.fetch_user_contributions.side_effect = Exception("API error")
            result = _count_corpus_audio_contributions("token", "alice")
            assert result == 0

    def test_returns_zero_when_response_not_list(self) -> None:
        with patch("internship_activity_tracker.services.batch.performance_export_service.CorpusClient") as MockClient:
            instance = MockClient.return_value
            instance.fetch_user_contributions.return_value = None
            result = _count_corpus_audio_contributions("token", "alice")
            assert result == 0


# ── Full CSV export tests ───────────────────────────────────────────


def _mock_batch(**kw: str) -> Batch:
    b = Batch(id=1, name="Summer 2025", **kw)
    return b


def _mock_user_dict(
    name: str = "Alice",
    corpus_username: str = "alice",
    gitlab_username: str = "alice_gl",
    team_name: str = "Alpha",
    batch_name: str = "Summer 2025",
) -> dict:
    return {
        "name": name,
        "corpus_username": corpus_username,
        "gitlab_username": gitlab_username,
        "team_name": team_name,
        "batch_name": batch_name,
    }


def _make_gl_result(
    username: str,
    total_commits: int = 10,
    mrs_opened: int = 5,
    mrs_merged: int = 3,
    issues_closed: int = 2,
    total_seconds: int = 7200,
    desc_scores: list[float | None] | None = None,
) -> dict:
    mrs_list = []
    if desc_scores:
        for s in desc_scores:
            mrs_list.append({"desc_score": s})
    return {
        "username": username,
        "status": "Success",
        "data": {
            "commit_stats": {"total": total_commits, "morning_commits": 0, "afternoon_commits": 0},
            "mr_stats": {"total": mrs_opened, "merged": mrs_merged, "opened": 0, "closed": 0, "assigned": 0},
            "issue_stats": {"total": 0, "closed": issues_closed, "opened": 0, "assigned": 0},
            "total_time_spent_seconds": total_seconds,
            "mrs": mrs_list,
        },
    }


class TestExportBatchPerformanceCsv:
    """Full integration-style tests with all external dependencies mocked."""

    @patch("internship_activity_tracker.services.batch.performance_export_service.list_batch_users")
    @patch("internship_activity_tracker.services.batch.performance_export_service.get_batch")
    @patch("internship_activity_tracker.services.batch.performance_export_service._count_corpus_audio_batch")
    @patch("internship_activity_tracker.services.batch.performance_export_service.get_standup_analytics")
    @patch("internship_activity_tracker.infrastructure.gitlab.batch.process_batch_users")
    def test_basic_csv_structure(
        self,
        mock_process: MagicMock,
        mock_standup: MagicMock,
        mock_audio_batch: MagicMock,
        mock_get_batch: MagicMock,
        mock_list_users: MagicMock,
    ) -> None:
        mock_get_batch.return_value = _mock_batch(start_date="2025-06-01", end_date="2025-06-30")
        mock_list_users.return_value = [
            _mock_user_dict("Alice", "alice", "alice_gl", "Alpha"),
            _mock_user_dict("Bob", "bob", "bob_gl", "Beta"),
        ]
        mock_process.return_value = [
            _make_gl_result("alice_gl", total_commits=10, mrs_opened=5, mrs_merged=3, issues_closed=2),
            _make_gl_result("bob_gl", total_commits=20, mrs_opened=8, mrs_merged=6, issues_closed=4),
        ]
        mock_standup.return_value = {
            "intern_daily_totals": {
                "alice": {"2025-06-01": 4},
                "bob": {"2025-06-01": 3},
            }
        }
        mock_audio_batch.return_value = {"alice": 5, "bob": 3}

        result = export_batch_performance_csv(
            MagicMock(),
            MagicMock(),
            MagicMock(),
            1,
            "token",
            since="2025-06-01",
            until="2025-06-01",
        )

        lines = result.strip().split("\n")
        assert len(lines) == 3
        assert "Total Commits" in lines[0]
        assert "Leaderboard Score" in lines[0]
        assert "Alice" in lines[1]
        assert "Bob" in lines[2]

    @patch("internship_activity_tracker.services.batch.performance_export_service.list_batch_users")
    @patch("internship_activity_tracker.services.batch.performance_export_service.get_batch")
    @patch("internship_activity_tracker.services.batch.performance_export_service._count_corpus_audio_batch")
    @patch("internship_activity_tracker.services.batch.performance_export_service.get_standup_analytics")
    @patch("internship_activity_tracker.infrastructure.gitlab.batch.process_batch_users")
    def test_numeric_columns_are_numbers(
        self,
        mock_process: MagicMock,
        mock_standup: MagicMock,
        mock_audio_batch: MagicMock,
        mock_get_batch: MagicMock,
        mock_list_users: MagicMock,
    ) -> None:
        mock_get_batch.return_value = _mock_batch(start_date="2025-06-01", end_date="2025-06-30")
        mock_list_users.return_value = [_mock_user_dict("Alice", "alice", "alice_gl", "Alpha")]
        mock_process.return_value = [
            _make_gl_result(
                "alice_gl", total_commits=10, mrs_opened=5, mrs_merged=3, issues_closed=2, total_seconds=3600
            ),
        ]
        mock_standup.return_value = {"intern_daily_totals": {"alice": {"2025-06-01": 4}}}
        mock_audio_batch.return_value = {"alice": 7}

        result = export_batch_performance_csv(
            MagicMock(),
            MagicMock(),
            MagicMock(),
            1,
            "token",
            since="2025-06-01",
            until="2025-06-01",
        )

        reader = csv.reader(io.StringIO(result))
        rows = list(reader)
        assert len(rows) == 2
        cols = rows[1]
        assert cols[5] == "10"
        assert cols[6] == "5"
        assert cols[7] == "3"
        assert cols[8] == "2"
        assert cols[9] == "7"
        assert cols[10] == "1.0"
        assert cols[11] == "100.0"
        assert cols[12] == "0"

    @patch("internship_activity_tracker.services.batch.performance_export_service.list_batch_users")
    @patch("internship_activity_tracker.services.batch.performance_export_service.get_batch")
    @patch("internship_activity_tracker.services.batch.performance_export_service._count_corpus_audio_batch")
    @patch("internship_activity_tracker.services.batch.performance_export_service.get_standup_analytics")
    @patch("internship_activity_tracker.infrastructure.gitlab.batch.process_batch_users")
    def test_intern_with_zero_activity_included(
        self,
        mock_process: MagicMock,
        mock_standup: MagicMock,
        mock_audio_batch: MagicMock,
        mock_get_batch: MagicMock,
        mock_list_users: MagicMock,
    ) -> None:
        mock_get_batch.return_value = _mock_batch(start_date="2025-06-01", end_date="2025-06-30")
        mock_list_users.return_value = [
            _mock_user_dict("Alice", "alice", "alice_gl", "Alpha"),
            _mock_user_dict("Inactive Intern", "inactive", "inactive_gl", "Beta"),
        ]
        mock_process.return_value = [
            _make_gl_result("alice_gl", total_commits=5, mrs_opened=2, mrs_merged=1, issues_closed=0),
        ]
        mock_standup.return_value = {"intern_daily_totals": {"alice": {"2025-06-01": 4}}}
        mock_audio_batch.return_value = {"alice": 2}

        result = export_batch_performance_csv(
            MagicMock(),
            MagicMock(),
            MagicMock(),
            1,
            "token",
            since="2025-06-01",
            until="2025-06-01",
        )

        reader = csv.reader(io.StringIO(result))
        rows = list(reader)
        assert len(rows) == 3
        inactive_row = rows[2]
        assert inactive_row[0] == "Inactive Intern"
        assert inactive_row[5] == "0"
        assert inactive_row[10] == "0.0"
        assert inactive_row[13] == "0"

    @patch("internship_activity_tracker.services.batch.performance_export_service.list_batch_users")
    @patch("internship_activity_tracker.services.batch.performance_export_service.get_batch")
    @patch("internship_activity_tracker.services.batch.performance_export_service._count_corpus_audio_batch")
    @patch("internship_activity_tracker.services.batch.performance_export_service.get_standup_analytics")
    @patch("internship_activity_tracker.infrastructure.gitlab.batch.process_batch_users")
    def test_no_corpus_token_zeros_corpus_columns(
        self,
        mock_process: MagicMock,
        mock_standup: MagicMock,
        mock_audio_batch: MagicMock,
        mock_get_batch: MagicMock,
        mock_list_users: MagicMock,
    ) -> None:
        mock_get_batch.return_value = _mock_batch(start_date="2025-06-01", end_date="2025-06-30")
        mock_list_users.return_value = [_mock_user_dict("Alice", "alice", "alice_gl", "Alpha")]
        mock_process.return_value = [
            _make_gl_result("alice_gl", total_commits=10, mrs_opened=5, mrs_merged=3, issues_closed=2),
        ]

        result = export_batch_performance_csv(
            MagicMock(),
            MagicMock(),
            MagicMock(),
            1,
            None,
            since="2025-06-01",
            until="2025-06-01",
        )

        mock_standup.assert_not_called()
        mock_audio_batch.assert_not_called()

        reader = csv.reader(io.StringIO(result))
        rows = list(reader)
        assert rows[1][9] == "0"
        assert rows[1][11] == "0.0"

    @patch("internship_activity_tracker.services.batch.performance_export_service.list_batch_users")
    @patch("internship_activity_tracker.services.batch.performance_export_service.get_batch")
    @patch("internship_activity_tracker.services.batch.performance_export_service._count_corpus_audio_batch")
    @patch("internship_activity_tracker.services.batch.performance_export_service.get_standup_analytics")
    @patch("internship_activity_tracker.infrastructure.gitlab.batch.process_batch_users")
    def test_gitlab_error_returns_partial_data(
        self,
        mock_process: MagicMock,
        mock_standup: MagicMock,
        mock_audio_batch: MagicMock,
        mock_get_batch: MagicMock,
        mock_list_users: MagicMock,
    ) -> None:
        mock_get_batch.return_value = _mock_batch(start_date="2025-06-01", end_date="2025-06-30")
        mock_list_users.return_value = [_mock_user_dict("Alice", "alice", "alice_gl", "Alpha")]
        mock_process.side_effect = Exception("GitLab is down")

        result = export_batch_performance_csv(
            MagicMock(),
            MagicMock(),
            MagicMock(),
            1,
            "token",
            since="2025-06-01",
            until="2025-06-01",
        )

        reader = csv.reader(io.StringIO(result))
        rows = list(reader)
        assert rows[1][5] == "0"
        assert rows[1][13] == "0"

    @patch("internship_activity_tracker.services.batch.performance_export_service.list_batch_users")
    @patch("internship_activity_tracker.services.batch.performance_export_service.get_batch")
    @patch("internship_activity_tracker.services.batch.performance_export_service._count_corpus_audio_batch")
    @patch("internship_activity_tracker.services.batch.performance_export_service.get_standup_analytics")
    @patch("internship_activity_tracker.infrastructure.gitlab.batch.process_batch_users")
    def test_standup_analytics_error_zeros_rate(
        self,
        mock_process: MagicMock,
        mock_standup: MagicMock,
        mock_audio_batch: MagicMock,
        mock_get_batch: MagicMock,
        mock_list_users: MagicMock,
    ) -> None:
        mock_get_batch.return_value = _mock_batch(start_date="2025-06-01", end_date="2025-06-30")
        mock_list_users.return_value = [_mock_user_dict("Alice", "alice", "alice_gl", "Alpha")]
        mock_process.return_value = [
            _make_gl_result("alice_gl", total_commits=5, mrs_opened=2, mrs_merged=1, issues_closed=0),
        ]
        mock_standup.side_effect = Exception("Corpus API error")

        result = export_batch_performance_csv(
            MagicMock(),
            MagicMock(),
            MagicMock(),
            1,
            "token",
            since="2025-06-01",
            until="2025-06-01",
        )

        reader = csv.reader(io.StringIO(result))
        rows = list(reader)
        assert rows[1][11] == "0.0"

    @patch("internship_activity_tracker.services.batch.performance_export_service.list_batch_users")
    @patch("internship_activity_tracker.services.batch.performance_export_service.get_batch")
    @patch("internship_activity_tracker.services.batch.performance_export_service._count_corpus_audio_batch")
    @patch("internship_activity_tracker.services.batch.performance_export_service.get_standup_analytics")
    @patch("internship_activity_tracker.infrastructure.gitlab.batch.process_batch_users")
    def test_leaderboard_score_calculation(
        self,
        mock_process: MagicMock,
        mock_standup: MagicMock,
        mock_audio_batch: MagicMock,
        mock_get_batch: MagicMock,
        mock_list_users: MagicMock,
    ) -> None:
        mock_get_batch.return_value = _mock_batch(start_date="2025-06-01", end_date="2025-06-30")
        mock_list_users.return_value = [
            _mock_user_dict("Alice", "alice", "alice_gl", "Alpha"),
            _mock_user_dict("Bob", "bob", "bob_gl", "Beta"),
        ]
        mock_process.return_value = [
            _make_gl_result("alice_gl", total_commits=10, mrs_opened=5, mrs_merged=3, issues_closed=2),
            _make_gl_result("bob_gl", total_commits=20, mrs_opened=8, mrs_merged=6, issues_closed=4),
        ]
        mock_standup.return_value = {"intern_daily_totals": {}}
        mock_audio_batch.return_value = {}

        result = export_batch_performance_csv(
            MagicMock(),
            MagicMock(),
            MagicMock(),
            1,
            "token",
            since="2025-06-01",
            until="2025-06-01",
        )

        reader = csv.reader(io.StringIO(result))
        rows = list(reader)
        assert int(rows[1][13]) == 41
        assert int(rows[2][13]) == 78

    @patch("internship_activity_tracker.services.batch.performance_export_service.list_batch_users")
    @patch("internship_activity_tracker.services.batch.performance_export_service.get_batch")
    @patch("internship_activity_tracker.services.batch.performance_export_service._count_corpus_audio_batch")
    @patch("internship_activity_tracker.services.batch.performance_export_service.get_standup_analytics")
    @patch("internship_activity_tracker.infrastructure.gitlab.batch.process_batch_users")
    def test_description_quality_score(
        self,
        mock_process: MagicMock,
        mock_standup: MagicMock,
        mock_audio_batch: MagicMock,
        mock_get_batch: MagicMock,
        mock_list_users: MagicMock,
    ) -> None:
        mock_get_batch.return_value = _mock_batch(start_date="2025-06-01", end_date="2025-06-30")
        mock_list_users.return_value = [_mock_user_dict("Alice", "alice", "alice_gl", "Alpha")]
        mock_process.return_value = [
            _make_gl_result("alice_gl", desc_scores=[80.0, 60.0, None]),
        ]
        mock_standup.return_value = {"intern_daily_totals": {}}
        mock_audio_batch.return_value = {}

        result = export_batch_performance_csv(
            MagicMock(),
            MagicMock(),
            MagicMock(),
            1,
            "token",
            since="2025-06-01",
            until="2025-06-01",
        )

        reader = csv.reader(io.StringIO(result))
        rows = list(reader)
        assert float(rows[1][12]) == 70.0

    @patch("internship_activity_tracker.services.batch.performance_export_service.list_batch_users")
    @patch("internship_activity_tracker.services.batch.performance_export_service.get_batch")
    @patch("internship_activity_tracker.services.batch.performance_export_service._count_corpus_audio_batch")
    @patch("internship_activity_tracker.services.batch.performance_export_service.get_standup_analytics")
    @patch("internship_activity_tracker.infrastructure.gitlab.batch.process_batch_users")
    def test_standup_rate_calculation(
        self,
        mock_process: MagicMock,
        mock_standup: MagicMock,
        mock_audio_batch: MagicMock,
        mock_get_batch: MagicMock,
        mock_list_users: MagicMock,
    ) -> None:
        mock_get_batch.return_value = _mock_batch(start_date="2025-06-01", end_date="2025-06-02")
        mock_list_users.return_value = [_mock_user_dict("Alice", "alice", "alice_gl", "Alpha")]
        mock_process.return_value = [_make_gl_result("alice_gl")]
        mock_standup.return_value = {
            "intern_daily_totals": {
                "alice": {
                    "2025-06-01": 4,
                    "2025-06-02": 2,
                }
            }
        }
        mock_audio_batch.return_value = {"alice": 0}

        result = export_batch_performance_csv(
            MagicMock(),
            MagicMock(),
            MagicMock(),
            1,
            "token",
            since="2025-06-01",
            until="2025-06-02",
        )

        reader = csv.reader(io.StringIO(result))
        rows = list(reader)
        assert float(rows[1][11]) == 75.0
