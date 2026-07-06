"""
Constants for the Supervisor Evaluation module.

Parameter registry
──────────────────
Each evaluation parameter is defined here with its key, display label, and
description.  To add a new parameter, simply add a new entry to
``EVALUATION_PARAMETERS`` and a corresponding member to ``EvaluationParameterKey``.

Rating scale
────────────
All parameters share a single 4-point Likert scale defined in ``EVALUATION_RATINGS``.
"""

from __future__ import annotations

from enum import Enum

# ── Parameter keys ────────────────────────────────────────────────────────────


class EvaluationParameterKey(str, Enum):
    """Supported supervisor evaluation parameter keys."""

    SHOWS_INITIATIVE = "shows_initiative"
    ACCEPTS_CRITICISM = "accepts_criticism"


# ── Rating scale ──────────────────────────────────────────────────────────────


class EvaluationRating(str, Enum):
    """4-point Likert scale shared by all evaluation parameters."""

    NEEDS_IMPROVEMENT = "needs_improvement"
    SATISFACTORY = "satisfactory"
    GOOD = "good"
    EXCELLENT = "excellent"


# ── Parameter registry ────────────────────────────────────────────────────────

EVALUATION_PARAMETERS: dict[str, dict[str, str]] = {
    EvaluationParameterKey.SHOWS_INITIATIVE: {
        "label": "Shows initiative",
        "description": ("Proactively identifying and acting on work without being explicitly told."),
    },
    EvaluationParameterKey.ACCEPTS_CRITICISM: {
        "label": "Accepts criticism",
        "description": ("Constructively accepts feedback and uses it to improve their work."),
    },
}

# ── Derived sets for fast validation ──────────────────────────────────────────

VALID_PARAMETER_KEYS: frozenset[str] = frozenset(EVALUATION_PARAMETERS.keys())
VALID_RATINGS: frozenset[str] = frozenset(r.value for r in EvaluationRating)
