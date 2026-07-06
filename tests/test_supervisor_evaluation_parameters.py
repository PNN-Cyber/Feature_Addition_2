"""Unit tests for the supervisor-evaluation parameter registry (#79).

These are pure/in-memory tests — no database required.
"""

from __future__ import annotations

from internship_activity_tracker.application.supervisor_evaluation_parameters import (
    RATING_SCALE,
    SUPERVISOR_EVALUATION_PARAMETERS,
    get_parameter_metadata,
    is_valid_parameter_key,
    list_parameter_metadata,
    parameter_label,
)

PARAMETER_KEY = "analyzes_problems_effectively"


def test_analyzes_problems_effectively_is_accepted_parameter_key():
    assert PARAMETER_KEY in SUPERVISOR_EVALUATION_PARAMETERS
    assert is_valid_parameter_key(PARAMETER_KEY)


def test_placeholder_key_is_replaced():
    # #79 refines the #66 placeholder ``problem_analysis`` into a labelled parameter.
    assert "problem_analysis" not in SUPERVISOR_EVALUATION_PARAMETERS
    assert not is_valid_parameter_key("problem_analysis")


def test_parameter_carries_expected_label():
    assert parameter_label(PARAMETER_KEY) == "Analyzes problems effectively"
    assert get_parameter_metadata(PARAMETER_KEY)["label"] == "Analyzes problems effectively"


def test_parameter_rated_on_shared_four_point_scale():
    assert RATING_SCALE == ("needs_improvement", "satisfactory", "good", "excellent")


def test_data_signals_surfaced_read_only():
    signals = get_parameter_metadata(PARAMETER_KEY)["data_signals"]
    sources = {signal["source"] for signal in signals}
    assert "code.swecha.org" in sources
    assert "learning.swecha.org" in sources

    by_source = {signal["source"]: signal for signal in signals}
    # code.swecha.org is already integrated → available now.
    assert by_source["code.swecha.org"]["available"] is True
    # learning.swecha.org (Moodle) is pending #58 → surfaced but not yet available.
    assert by_source["learning.swecha.org"]["available"] is False


def test_registry_is_single_source_of_truth():
    metadata = list_parameter_metadata()
    keys_from_metadata = tuple(item["key"] for item in metadata)
    assert keys_from_metadata == SUPERVISOR_EVALUATION_PARAMETERS
    # Every parameter has a non-empty human-facing label.
    assert all(item["label"] for item in metadata)


def test_unknown_key_falls_back_to_key_for_label():
    assert parameter_label("not_a_real_parameter") == "not_a_real_parameter"
    assert not is_valid_parameter_key("not_a_real_parameter")
