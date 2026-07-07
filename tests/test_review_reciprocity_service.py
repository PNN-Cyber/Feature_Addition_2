"""Tests for the review reciprocity service."""

from __future__ import annotations

from unittest.mock import MagicMock, patch

from internship_activity_tracker.application.review_reciprocity_service import (
    DEFAULT_RECIPROCITY_WEIGHT,
    compute_suggested_grade,
    get_reciprocity_ratio,
    get_reciprocity_ratio_by_gitlab_username,
    get_reciprocity_stat,
    get_reciprocity_stat_by_gitlab_username,
    get_reciprocity_stats_for_usernames,
)
from internship_activity_tracker.infrastructure.models import ReviewReciprocityStat, User


class TestComputeSuggestedGrade:
    """Tests for the compute_suggested_grade function."""

    def test_perfect_reciprocity(self):
        """A perfect ratio (1.0) should add full reciprocity contribution."""
        grade = compute_suggested_grade(
            base_score=80,
            reciprocity_ratio=1.0,
            max_base_score=100,
            reciprocity_weight=0.15,
        )
        # (0.85 * 80) + (0.15 * 1.0 * 100) = 68 + 15 = 83.0
        assert grade == 83.0

    def test_no_reciprocity(self):
        """A zero ratio should add no reciprocity contribution."""
        grade = compute_suggested_grade(
            base_score=80,
            reciprocity_ratio=0.0,
            max_base_score=100,
            reciprocity_weight=0.15,
        )
        # (0.85 * 80) + (0.15 * 0.0 * 100) = 68 + 0 = 68.0
        assert grade == 68.0

    def test_partial_reciprocity(self):
        """A partial ratio should contribute proportionally."""
        grade = compute_suggested_grade(
            base_score=60,
            reciprocity_ratio=0.5,
            max_base_score=100,
            reciprocity_weight=0.15,
        )
        # (0.85 * 60) + (0.15 * 0.5 * 100) = 51 + 7.5 = 58.5
        assert grade == 58.5

    def test_zero_base_score(self):
        """A zero base score should still allow reciprocity contribution."""
        grade = compute_suggested_grade(
            base_score=0,
            reciprocity_ratio=1.0,
            max_base_score=100,
            reciprocity_weight=0.15,
        )
        # (0.85 * 0) + (0.15 * 1.0 * 100) = 0 + 15 = 15.0
        assert grade == 15.0

    def test_default_weight(self):
        """Should use DEFAULT_RECIPROCITY_WEIGHT when not specified."""
        grade = compute_suggested_grade(
            base_score=100,
            reciprocity_ratio=1.0,
            max_base_score=100,
        )
        expected = (1.0 - DEFAULT_RECIPROCITY_WEIGHT) * 100 + DEFAULT_RECIPROCITY_WEIGHT * 100
        assert grade == round(expected, 2)

    def test_clamps_ratio_to_valid_range(self):
        """Should clamp reciprocity_ratio to 0.0–1.0."""
        grade_high = compute_suggested_grade(50, 1.5, max_base_score=100)
        grade_low = compute_suggested_grade(50, -0.5, max_base_score=100)
        # With ratio clamped to 1.0
        expected_high = (1.0 - 0.15) * 50 + 0.15 * 100
        # With ratio clamped to 0.0
        expected_low = (1.0 - 0.15) * 50 + 0.0
        assert grade_high == round(expected_high, 2)
        assert grade_low == round(expected_low, 2)

    def test_clamps_weight_to_valid_range(self):
        """Should clamp reciprocity_weight to 0.0–1.0."""
        grade_high = compute_suggested_grade(50, 1.0, max_base_score=100, reciprocity_weight=1.5)
        grade_low = compute_suggested_grade(50, 1.0, max_base_score=100, reciprocity_weight=-0.5)
        # With weight clamped to 1.0
        assert grade_high == 100.0
        # With weight clamped to 0.0
        assert grade_low == 50.0

    def test_different_max_base_score(self):
        """Should work with different max_base_score values."""
        grade = compute_suggested_grade(
            base_score=200,
            reciprocity_ratio=0.75,
            max_base_score=300,
            reciprocity_weight=0.15,
        )
        # (0.85 * 200) + (0.15 * 0.75 * 300) = 170 + 33.75 = 203.75
        assert grade == 203.75


class TestGetReciprocityStat:
    """Tests for get_reciprocity_stat."""

    def test_returns_none_when_no_stat(self):
        """Should return None when no stat exists for the user."""
        session = MagicMock()
        session.scalar.return_value = None
        result = get_reciprocity_stat(session, user_id=1)
        assert result is None

    def test_returns_stat_when_exists(self):
        """Should return the stat when it exists."""
        session = MagicMock()
        mock_stat = MagicMock(spec=ReviewReciprocityStat)
        mock_stat.user_id = 1
        mock_stat.reciprocity_ratio = 0.75
        session.scalar.return_value = mock_stat
        result = get_reciprocity_stat(session, user_id=1)
        assert result is not None
        assert result.reciprocity_ratio == 0.75

    def test_returns_latest_stat(self):
        """Should order by calculated_at desc and return the latest."""
        session = MagicMock()
        mock_stat = MagicMock(spec=ReviewReciprocityStat)
        mock_stat.user_id = 1
        mock_stat.reciprocity_ratio = 0.9
        session.scalar.return_value = mock_stat
        result = get_reciprocity_stat(session, user_id=1)
        assert result is not None
        assert result.reciprocity_ratio == 0.9
        # Verify ordering
        call_args = session.scalar.call_args[0][0]
        assert "calculated_at" in str(call_args).lower()


class TestGetReciprocityRatio:
    """Tests for get_reciprocity_ratio."""

    def test_returns_zero_when_no_stat(self):
        """Should return 0.0 when no stat exists."""
        session = MagicMock()
        session.scalar.return_value = None
        result = get_reciprocity_ratio(session, user_id=1)
        assert result == 0.0

    def test_returns_ratio_when_stat_exists(self):
        """Should return the ratio from the stat."""
        session = MagicMock()
        mock_stat = MagicMock(spec=ReviewReciprocityStat)
        mock_stat.reciprocity_ratio = 0.6
        session.scalar.return_value = mock_stat
        result = get_reciprocity_ratio(session, user_id=1)
        assert result == 0.6


class TestGetReciprocityStatByGitlabUsername:
    """Tests for get_reciprocity_stat_by_gitlab_username."""

    def test_returns_none_when_user_not_found(self):
        """Should return None when the user is not found."""
        session = MagicMock()
        session.scalar.return_value = None
        result = get_reciprocity_stat_by_gitlab_username(session, "nonexistent")
        assert result is None

    def test_returns_stat_when_user_and_stat_exist(self):
        """Should return the stat when both user and stat exist."""
        session = MagicMock()
        mock_user = MagicMock(spec=User)
        mock_user.id = 42
        mock_stat = MagicMock(spec=ReviewReciprocityStat)
        mock_stat.user_id = 42
        mock_stat.reciprocity_ratio = 0.8

        # First call returns user, second call returns stat
        session.scalar.side_effect = [mock_user, mock_stat]
        result = get_reciprocity_stat_by_gitlab_username(session, "alice")
        assert result is not None
        assert result.reciprocity_ratio == 0.8

    def test_returns_none_when_user_exists_but_no_stat(self):
        """Should return None when user exists but no stat."""
        session = MagicMock()
        mock_user = MagicMock(spec=User)
        mock_user.id = 42
        session.scalar.side_effect = [mock_user, None]
        result = get_reciprocity_stat_by_gitlab_username(session, "alice")
        assert result is None


class TestGetReciprocityRatioByGitlabUsername:
    """Tests for get_reciprocity_ratio_by_gitlab_username."""

    def test_returns_zero_when_user_not_found(self):
        """Should return 0.0 when the user is not found."""
        session = MagicMock()
        session.scalar.return_value = None
        result = get_reciprocity_ratio_by_gitlab_username(session, "nonexistent")
        assert result == 0.0

    def test_returns_ratio_when_stat_exists(self):
        """Should return the ratio when stat exists."""
        session = MagicMock()
        mock_user = MagicMock(spec=User)
        mock_user.id = 42
        mock_stat = MagicMock(spec=ReviewReciprocityStat)
        mock_stat.reciprocity_ratio = 0.7
        session.scalar.side_effect = [mock_user, mock_stat]
        result = get_reciprocity_ratio_by_gitlab_username(session, "alice")
        assert result == 0.7


class TestGetReciprocityStatsForUsernames:
    """Tests for get_reciprocity_stats_for_usernames."""

    def test_returns_empty_dict_for_empty_list(self):
        """Should return empty dict for empty username list."""
        session = MagicMock()
        result = get_reciprocity_stats_for_usernames(session, [])
        assert result == {}

    def test_returns_zeros_for_nonexistent_users(self):
        """Should return 0.0 for usernames with no matching users."""
        session = MagicMock()
        session.scalars.return_value.all.return_value = []
        result = get_reciprocity_stats_for_usernames(session, ["nobody"])
        assert result == {"nobody": 0.0}

    def test_returns_zeros_when_no_stats_exist(self):
        """Should return 0.0 when users exist but no stats."""
        session = MagicMock()
        mock_user = MagicMock(spec=User)
        mock_user.id = 1
        mock_user.gitlab_username = "alice"

        # First scalars call returns users, second returns empty stats
        session.scalars.side_effect = [
            MagicMock(all=MagicMock(return_value=[mock_user])),
            MagicMock(all=MagicMock(return_value=[])),
        ]
        result = get_reciprocity_stats_for_usernames(session, ["alice"])
        assert result == {"alice": 0.0}

    def test_returns_ratios_when_stats_exist(self):
        """Should return ratios when both users and stats exist."""
        session = MagicMock()
        mock_user = MagicMock(spec=User)
        mock_user.id = 1
        mock_user.gitlab_username = "alice"

        mock_stat = MagicMock(spec=ReviewReciprocityStat)
        mock_stat.user_id = 1
        mock_stat.reciprocity_ratio = 0.85
        mock_stat.calculated_at = "2026-10-27T00:00:00Z"

        # First scalars call returns users, second returns stats
        session.scalars.side_effect = [
            MagicMock(all=MagicMock(return_value=[mock_user])),
            MagicMock(all=MagicMock(return_value=[mock_stat])),
        ]
        result = get_reciprocity_stats_for_usernames(session, ["alice"])
        assert result == {"alice": 0.85}

    def test_latest_stat_wins_for_duplicates(self):
        """Should use the latest stat when multiple exist for a user."""
        session = MagicMock()
        mock_user = MagicMock(spec=User)
        mock_user.id = 1
        mock_user.gitlab_username = "alice"

        mock_stat_old = MagicMock(spec=ReviewReciprocityStat)
        mock_stat_old.user_id = 1
        mock_stat_old.reciprocity_ratio = 0.5
        mock_stat_old.calculated_at = "2026-10-26T00:00:00Z"

        mock_stat_new = MagicMock(spec=ReviewReciprocityStat)
        mock_stat_new.user_id = 1
        mock_stat_new.reciprocity_ratio = 0.9
        mock_stat_new.calculated_at = "2026-10-27T00:00:00Z"

        session.scalars.side_effect = [
            MagicMock(all=MagicMock(return_value=[mock_user])),
            MagicMock(all=MagicMock(return_value=[mock_stat_old, mock_stat_new])),
        ]
        result = get_reciprocity_stats_for_usernames(session, ["alice"])
        assert result == {"alice": 0.9}

    def test_handles_multiple_users(self):
        """Should return ratios for multiple users correctly."""
        session = MagicMock()
        mock_user_a = MagicMock(spec=User)
        mock_user_a.id = 1
        mock_user_a.gitlab_username = "alice"

        mock_user_b = MagicMock(spec=User)
        mock_user_b.id = 2
        mock_user_b.gitlab_username = "bob"

        mock_stat_a = MagicMock(spec=ReviewReciprocityStat)
        mock_stat_a.user_id = 1
        mock_stat_a.reciprocity_ratio = 0.9
        mock_stat_a.calculated_at = "2026-10-27T00:00:00Z"

        mock_stat_b = MagicMock(spec=ReviewReciprocityStat)
        mock_stat_b.user_id = 2
        mock_stat_b.reciprocity_ratio = 0.3
        mock_stat_b.calculated_at = "2026-10-27T00:00:00Z"

        session.scalars.side_effect = [
            MagicMock(all=MagicMock(return_value=[mock_user_a, mock_user_b])),
            MagicMock(all=MagicMock(return_value=[mock_stat_a, mock_stat_b])),
        ]
        result = get_reciprocity_stats_for_usernames(session, ["alice", "bob", "charlie"])
        assert result == {"alice": 0.9, "bob": 0.3, "charlie": 0.0}


class TestLeaderboardBuildMemberRow:
    """Tests that the leaderboard _build_member_row correctly includes reciprocity fields."""

    def _get_build_member_row(self):
        """Import _build_member_row from the module, patching the unavailable gitlab import."""
        import sys

        # Patch the batch module before leaderboard_service is imported
        mock_batch = MagicMock()
        mock_batch.process_batch_users = MagicMock(return_value=[])

        patcher = patch.dict(
            "sys.modules",
            {
                "internship_activity_tracker.infrastructure.gitlab.batch": mock_batch,
                "internship_activity_tracker.infrastructure.gitlab": MagicMock(),
            },
            clear=False,
        )
        patcher.start()

        # Remove cached import if present
        if "internship_activity_tracker.application.leaderboard_service" in sys.modules:
            del sys.modules["internship_activity_tracker.application.leaderboard_service"]

        from internship_activity_tracker.application.leaderboard_service import _build_member_row

        patcher.stop()
        return _build_member_row

    def test_reciprocity_fields_in_member_row(self):
        """_build_member_row should include reciprocity_ratio and composite_grade."""
        _build_member_row = self._get_build_member_row()

        result = {
            "username": "alice",
            "status": "Success",
            "data": {
                "commit_stats": {"total": 10, "morning_commits": 5, "afternoon_commits": 5},
                "mr_stats": {"total": 3, "merged": 2, "opened": 1, "closed": 0, "assigned": 1},
                "issue_stats": {"total": 5, "closed": 4, "assigned": 2},
            },
        }

        row = _build_member_row(result, reciprocity_ratio=0.8)
        assert row["reciprocity_ratio"] == 0.8
        assert row["composite_grade"] > 0
        assert row["score"] > 0

    def test_error_row_does_not_include_reciprocity(self):
        """Error rows should not include reciprocity fields (they have minimal fields)."""
        _build_member_row = self._get_build_member_row()

        result = {"username": "alice", "status": "Error", "error": "GitLab API failure"}
        row = _build_member_row(result, reciprocity_ratio=0.8)
        assert row["username"] == "alice"
        assert row["status"] == "Error"
        assert "reciprocity_ratio" not in row
        assert "composite_grade" not in row
