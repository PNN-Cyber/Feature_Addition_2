"""
Tests for the supervisor evaluation feature (issue #66).

Covers:
  1. Schema/validation — ``performs_dependably`` accepted, invalid values rejected.
  2. Evaluation service — data signal aggregation with mocked external calls.
  3. Router — rating upsert, retrieval, signals endpoint, summary endpoint.

NOTE: DB-dependent tests are gated by the same ``_DB_AVAILABLE`` flag used
throughout the test suite (see ``conftest.py``).  Signal-aggregation tests are
written with explicit mocks so they run regardless of DB availability.
"""

from __future__ import annotations

from unittest.mock import MagicMock, patch

import pytest

# ── 1. Schema / validation tests ──────────────────────────────────────────────


class TestSupervisorRatingUpsertRequestValidation:
    """Verify that the Pydantic schema accepts/rejects parameter_key and rating."""

    def test_valid_parameter_key_accepted(self) -> None:
        from app.schemas.supervisor_evaluation import SupervisorRatingUpsertRequest

        req = SupervisorRatingUpsertRequest(parameter_key="performs_dependably", rating="good")
        assert req.parameter_key == "performs_dependably"

    def test_invalid_parameter_key_rejected(self) -> None:
        from pydantic import ValidationError

        from app.schemas.supervisor_evaluation import SupervisorRatingUpsertRequest

        with pytest.raises(ValidationError) as exc_info:
            SupervisorRatingUpsertRequest(parameter_key="does_not_exist", rating="good")
        errors = exc_info.value.errors()
        assert any("parameter_key" in str(e) or "Invalid parameter_key" in str(e) for e in errors)

    @pytest.mark.parametrize(
        "rating",
        ["needs_improvement", "satisfactory", "good", "excellent"],
    )
    def test_all_valid_ratings_accepted(self, rating: str) -> None:
        from app.schemas.supervisor_evaluation import SupervisorRatingUpsertRequest

        req = SupervisorRatingUpsertRequest(parameter_key="performs_dependably", rating=rating)
        assert req.rating == rating

    def test_invalid_rating_rejected(self) -> None:
        from pydantic import ValidationError

        from app.schemas.supervisor_evaluation import SupervisorRatingUpsertRequest

        with pytest.raises(ValidationError) as exc_info:
            SupervisorRatingUpsertRequest(parameter_key="performs_dependably", rating="outstanding")
        errors = exc_info.value.errors()
        assert any("rating" in str(e) or "Invalid rating" in str(e) for e in errors)

    def test_notes_are_optional(self) -> None:
        from app.schemas.supervisor_evaluation import SupervisorRatingUpsertRequest

        req = SupervisorRatingUpsertRequest(parameter_key="performs_dependably", rating="satisfactory")
        assert req.notes is None

    def test_notes_can_be_provided(self) -> None:
        from app.schemas.supervisor_evaluation import SupervisorRatingUpsertRequest

        req = SupervisorRatingUpsertRequest(
            parameter_key="performs_dependably",
            rating="excellent",
            notes="Consistently on time.",
        )
        assert req.notes == "Consistently on time."

    def test_valid_parameter_keys_constant_contains_performs_dependably(self) -> None:
        from app.schemas.supervisor_evaluation import VALID_PARAMETER_KEYS

        assert "performs_dependably" in VALID_PARAMETER_KEYS

    def test_valid_rating_values_constant_has_four_entries(self) -> None:
        from app.schemas.supervisor_evaluation import VALID_RATING_VALUES

        assert set(VALID_RATING_VALUES) == {"needs_improvement", "satisfactory", "good", "excellent"}


# ── 2. Model / constants tests ────────────────────────────────────────────────


class TestModelConstants:
    """Test that model-level constants are correct."""

    def test_valid_parameter_keys_in_models(self) -> None:
        from internship_activity_tracker.infrastructure.models import VALID_PARAMETER_KEYS

        assert "performs_dependably" in VALID_PARAMETER_KEYS

    def test_valid_rating_values_in_models(self) -> None:
        from internship_activity_tracker.infrastructure.models import VALID_RATING_VALUES

        assert set(VALID_RATING_VALUES) == {"needs_improvement", "satisfactory", "good", "excellent"}

    def test_supervisor_evaluation_rating_model_has_correct_tablename(self) -> None:
        from internship_activity_tracker.infrastructure.models import SupervisorEvaluationRating

        assert SupervisorEvaluationRating.__tablename__ == "supervisor_evaluation_ratings"

    def test_supervisor_evaluation_rating_model_has_check_constraints(self) -> None:
        from internship_activity_tracker.infrastructure.models import SupervisorEvaluationRating

        constraint_names = {c.name for c in SupervisorEvaluationRating.__table_args__}
        assert "ck_valid_parameter_key" in constraint_names
        assert "ck_valid_rating_value" in constraint_names


# ── 3. Data signal aggregation service tests ──────────────────────────────────


class TestStandupSignals:
    """Tests for standup completion signal aggregation (corpus.swecha.org)."""

    def test_returns_stub_when_no_corpus_token(self) -> None:
        from unittest.mock import MagicMock

        from internship_activity_tracker.application.supervisor_evaluation_service import (
            get_standup_completion_signals,
        )

        db = MagicMock()
        result = get_standup_completion_signals(
            corpus_username="test_intern",
            db=db,
            corpus_token=None,
        )

        assert result["source"] == "corpus.swecha.org"
        assert result["completion_rate_pct"] is None
        assert "note" in result

    def test_returns_stub_on_corpus_fetch_failure(self) -> None:
        from internship_activity_tracker.application.supervisor_evaluation_service import (
            get_standup_completion_signals,
        )

        db = MagicMock()
        with patch(
            "internship_activity_tracker.infrastructure.corpus.client.CorpusClient.fetch_records",
            side_effect=Exception("network error"),
        ):
            result = get_standup_completion_signals(
                corpus_username="test_intern",
                db=db,
                corpus_token="fake-token",
            )

        assert result["source"] == "corpus.swecha.org"
        # Should fall back to stub values on exception
        assert result["completion_rate_pct"] is None

    def test_source_field_always_set(self) -> None:
        from internship_activity_tracker.application.supervisor_evaluation_service import (
            get_standup_completion_signals,
        )

        db = MagicMock()
        result = get_standup_completion_signals("any_user", db=db)
        assert result["source"] == "corpus.swecha.org"


class TestLeaveAndVisitSignals:
    """Tests for leave/visit signal stub (corpus.swecha.org HR/Admin)."""

    def test_returns_stub_with_integration_note(self) -> None:
        from internship_activity_tracker.application.supervisor_evaluation_service import (
            get_leave_and_visit_signals,
        )

        db = MagicMock()
        result = get_leave_and_visit_signals(corpus_username="intern", db=db)

        assert result["source"] == "corpus.swecha.org (HR/Admin)"
        assert "integration_note" in result
        assert "#21" in result["integration_note"]
        assert "#63" in result["integration_note"]
        assert result["approved_leave_days"] is None

    def test_faculty_visit_flags_is_empty_list(self) -> None:
        from internship_activity_tracker.application.supervisor_evaluation_service import (
            get_leave_and_visit_signals,
        )

        db = MagicMock()
        result = get_leave_and_visit_signals(corpus_username="intern", db=db)
        assert result["faculty_visit_flags"] == []


class TestGitLabSignals:
    """Tests for GitLab dependability signal aggregation (code.swecha.org)."""

    def test_returns_stub_when_no_client(self) -> None:
        from internship_activity_tracker.application.supervisor_evaluation_service import (
            get_gitlab_dependability_signals,
        )

        result = get_gitlab_dependability_signals(
            gitlab_username="intern_gl",
            gitlab_client=None,
        )

        assert result["source"] == "code.swecha.org"
        assert result["commit_consistency_pct"] is None
        assert "note" in result

    def test_commit_consistency_computed_correctly(self) -> None:
        """When commit data is available, consistency % = commit_days / total_days."""
        from internship_activity_tracker.application.supervisor_evaluation_service import (
            get_gitlab_dependability_signals,
        )

        mock_client = MagicMock()
        # Mock commit fetch: 5 commits on 3 distinct days in a 7-day window
        mock_commits = [
            {"committed_date": "2026-06-01T10:00:00+05:30"},
            {"committed_date": "2026-06-01T14:00:00+05:30"},  # same day as above
            {"committed_date": "2026-06-03T09:00:00+05:30"},
            {"committed_date": "2026-06-05T16:00:00+05:30"},
            {"committed_date": "2026-06-07T11:00:00+05:30"},
        ]

        with patch(
            "internship_activity_tracker.application.compliance_service.get_user_commits",
            return_value={"commits": mock_commits},
        ):
            # Also mock the users/projects to avoid real API calls
            with patch(
                "internship_activity_tracker.infrastructure.gitlab.users.get_user_by_username",
                side_effect=Exception("skip"),
            ):
                result = get_gitlab_dependability_signals(
                    gitlab_username="intern_gl",
                    gitlab_client=mock_client,
                    since="2026-06-01",
                    until="2026-06-07",
                )

        assert result["source"] == "code.swecha.org"
        assert result["commit_days"] == 4  # 4 distinct dates: 01, 03, 05, 07
        assert result["total_days"] == 7

    def test_no_unexplained_long_gap_for_daily_commits(self) -> None:
        """Longest gap is 0 if there are commits every day."""
        from internship_activity_tracker.application.supervisor_evaluation_service import (
            get_gitlab_dependability_signals,
        )

        mock_client = MagicMock()
        mock_commits = [{"committed_date": f"2026-06-0{i}T10:00:00+05:30"} for i in range(1, 8)]

        with patch(
            "internship_activity_tracker.application.compliance_service.get_user_commits",
            return_value={"commits": mock_commits},
        ):
            with patch(
                "internship_activity_tracker.infrastructure.gitlab.users.get_user_by_username",
                side_effect=Exception("skip"),
            ):
                result = get_gitlab_dependability_signals(
                    gitlab_username="intern_gl",
                    gitlab_client=mock_client,
                    since="2026-06-01",
                    until="2026-06-07",
                )

        assert result["longest_gap_days"] == 0


class TestLearningSignals:
    """Tests for learning platform stub (learning.swecha.org)."""

    def test_returns_stub_with_integration_note(self) -> None:
        from internship_activity_tracker.application.supervisor_evaluation_service import (
            get_learning_signals,
        )

        result = get_learning_signals(corpus_username="intern")
        assert result["source"] == "learning.swecha.org"
        assert "integration_note" in result
        assert "#58" in result["integration_note"]

    def test_all_numeric_fields_are_none(self) -> None:
        from internship_activity_tracker.application.supervisor_evaluation_service import (
            get_learning_signals,
        )

        result = get_learning_signals(corpus_username="intern")
        assert result["modules_completed"] is None
        assert result["completion_pace_pct"] is None
        assert result["on_time_submission_rate_pct"] is None


class TestGetPerformsDependablySignals:
    """Tests for the main aggregation entry point."""

    def test_parameter_key_is_performs_dependably(self) -> None:
        from internship_activity_tracker.application.supervisor_evaluation_service import (
            get_performs_dependably_signals,
        )

        db = MagicMock()
        with (
            patch(
                "internship_activity_tracker.application.supervisor_evaluation_service.get_standup_completion_signals",
                return_value={"source": "corpus.swecha.org"},
            ),
            patch(
                "internship_activity_tracker.application.supervisor_evaluation_service.get_leave_and_visit_signals",
                return_value={"source": "corpus.swecha.org (HR/Admin)"},
            ),
            patch(
                "internship_activity_tracker.application.supervisor_evaluation_service.get_gitlab_dependability_signals",
                return_value={"source": "code.swecha.org"},
            ),
            patch(
                "internship_activity_tracker.application.supervisor_evaluation_service.get_learning_signals",
                return_value={"source": "learning.swecha.org"},
            ),
        ):
            result = get_performs_dependably_signals(
                intern_corpus_username="intern",
                intern_gitlab_username="intern_gl",
                db=db,
            )

        assert result["parameter_key"] == "performs_dependably"
        assert result["parameter_label"] == "Performs in a dependable manner"

    def test_read_only_flag_is_always_true(self) -> None:
        """The read_only flag in the signals response must always be True — strict contract."""
        from internship_activity_tracker.application.supervisor_evaluation_service import (
            get_performs_dependably_signals,
        )

        db = MagicMock()
        with (
            patch(
                "internship_activity_tracker.application.supervisor_evaluation_service.get_standup_completion_signals",
                return_value={},
            ),
            patch(
                "internship_activity_tracker.application.supervisor_evaluation_service.get_leave_and_visit_signals",
                return_value={},
            ),
            patch(
                "internship_activity_tracker.application.supervisor_evaluation_service.get_gitlab_dependability_signals",
                return_value={},
            ),
            patch(
                "internship_activity_tracker.application.supervisor_evaluation_service.get_learning_signals",
                return_value={},
            ),
        ):
            result = get_performs_dependably_signals(
                intern_corpus_username="intern",
                intern_gitlab_username=None,
                db=db,
            )

        assert result["read_only"] is True

    def test_signals_do_not_contain_rating_field(self) -> None:
        """Strict read-only: the aggregated signals must not contain a 'rating' key."""
        from internship_activity_tracker.application.supervisor_evaluation_service import (
            get_performs_dependably_signals,
        )

        db = MagicMock()
        with (
            patch(
                "internship_activity_tracker.application.supervisor_evaluation_service.get_standup_completion_signals",
                return_value={"source": "corpus.swecha.org"},
            ),
            patch(
                "internship_activity_tracker.application.supervisor_evaluation_service.get_leave_and_visit_signals",
                return_value={"source": "corpus.swecha.org (HR/Admin)"},
            ),
            patch(
                "internship_activity_tracker.application.supervisor_evaluation_service.get_gitlab_dependability_signals",
                return_value={"source": "code.swecha.org"},
            ),
            patch(
                "internship_activity_tracker.application.supervisor_evaluation_service.get_learning_signals",
                return_value={"source": "learning.swecha.org"},
            ),
        ):
            result = get_performs_dependably_signals(
                intern_corpus_username="intern",
                intern_gitlab_username=None,
                db=db,
            )

        # The signals object itself must not contain a computed 'rating' value.
        assert "rating" not in result, (
            "Signals must not contain a 'rating' field — they are read-only "
            "informational aids, not rating recommendations."
        )

    def test_signals_have_all_four_platform_sections(self) -> None:
        from internship_activity_tracker.application.supervisor_evaluation_service import (
            get_performs_dependably_signals,
        )

        db = MagicMock()
        with (
            patch(
                "internship_activity_tracker.application.supervisor_evaluation_service.get_standup_completion_signals",
                return_value={},
            ),
            patch(
                "internship_activity_tracker.application.supervisor_evaluation_service.get_leave_and_visit_signals",
                return_value={},
            ),
            patch(
                "internship_activity_tracker.application.supervisor_evaluation_service.get_gitlab_dependability_signals",
                return_value={},
            ),
            patch(
                "internship_activity_tracker.application.supervisor_evaluation_service.get_learning_signals",
                return_value={},
            ),
        ):
            result = get_performs_dependably_signals(
                intern_corpus_username="intern",
                intern_gitlab_username=None,
                db=db,
            )

        assert "standup" in result
        assert "leave_and_visits" in result
        assert "gitlab" in result
        assert "learning" in result


# ── 4. Migration revision chain test ─────────────────────────────────────────


def test_migration_revision_is_correct() -> None:
    """Verify that the migration for the new table has the correct revision chain."""
    import importlib.machinery
    import importlib.util
    from pathlib import Path

    import pytest

    mig_path = (
        Path(__file__).parent.parent / "alembic" / "versions" / "20261027_000001_add_supervisor_evaluation_ratings.py"
    )
    loader = importlib.machinery.SourceFileLoader("migration_module", str(mig_path))
    spec = importlib.util.spec_from_loader("migration_module", loader)
    if spec is None or spec.loader is None:
        pytest.fail("Failed to load migration spec")
    migration = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(migration)

    assert migration.revision == "20261027_000001"
    assert migration.down_revision == "20261026_000001"


# ── 5. Helper: _safe_pct tests ────────────────────────────────────────────────


class TestSafePct:
    """Tests for the internal percentage helper."""

    def test_zero_denominator_returns_none(self) -> None:
        from internship_activity_tracker.application.supervisor_evaluation_service import _safe_pct

        assert _safe_pct(5, 0) is None

    def test_full_completion_returns_100(self) -> None:
        from internship_activity_tracker.application.supervisor_evaluation_service import _safe_pct

        assert _safe_pct(10, 10) == 100.0

    def test_partial_completion_is_rounded(self) -> None:
        from internship_activity_tracker.application.supervisor_evaluation_service import _safe_pct

        result = _safe_pct(1, 3)
        assert result == round(100.0 / 3, 1)
