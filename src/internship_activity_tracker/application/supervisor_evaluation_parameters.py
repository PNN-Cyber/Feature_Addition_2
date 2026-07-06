"""Registry of supervisor-evaluation rubric parameters.

Single source of truth for the behavioral parameters that make up the
structured supervisor evaluation rubric (#66). Each parameter carries:

* ``key``          — the value accepted for ``parameter_key`` on
                     ``supervisor_evaluation_ratings``.
* ``label``        — the human-facing label shown in the mentor evaluation
                     form and the read-only view for intern/faculty/Incharge.
* ``description``  — a short definition of the behavior being rated.
* ``data_signals`` — read-only supporting signals surfaced *next to* the
                     rating field to inform (never auto-set) the mentor's
                     human judgment.

The rating itself always stays a human judgment call by the mentor — data
signals are advisory only.
"""

from __future__ import annotations

from typing import TypedDict

# 4-point scale shared by every parameter, ordered worst → best.
RATING_SCALE: tuple[str, ...] = ("needs_improvement", "satisfactory", "good", "excellent")


class DataSignal(TypedDict):
    """A read-only supporting signal surfaced alongside a rating field."""

    source: str
    description: str
    available: bool


class ParameterMetadata(TypedDict):
    """Full metadata for one rubric parameter."""

    key: str
    label: str
    description: str
    data_signals: list[DataSignal]


# Ordered rubric definition. The order here drives the order parameters are
# presented in the evaluation form and read-only views.
SUPERVISOR_EVALUATION_PARAMETER_METADATA: tuple[ParameterMetadata, ...] = (
    {
        "key": "dependability",
        "label": "Dependability",
        "description": "Can be relied on to follow through on commitments.",
        "data_signals": [],
    },
    {
        "key": "cooperation",
        "label": "Cooperation",
        "description": "Works well with peers, mentors, and stakeholders.",
        "data_signals": [],
    },
    {
        "key": "interest_in_work",
        "label": "Interest in work",
        "description": "Shows genuine engagement and enthusiasm for the work.",
        "data_signals": [],
    },
    {
        "key": "learns_quickly",
        "label": "Learns quickly",
        "description": "Picks up new tools, concepts, and feedback rapidly.",
        "data_signals": [],
    },
    {
        "key": "initiative",
        "label": "Initiative",
        "description": "Acts proactively without waiting to be told.",
        "data_signals": [],
    },
    {
        "key": "quality_of_work",
        "label": "Quality of work",
        "description": "Produces accurate, thorough, and polished output.",
        "data_signals": [],
    },
    {
        "key": "accepts_responsibility",
        "label": "Accepts responsibility",
        "description": "Owns outcomes, including mistakes.",
        "data_signals": [],
    },
    {
        "key": "accepts_criticism",
        "label": "Accepts criticism",
        "description": "Responds constructively to feedback.",
        "data_signals": [],
    },
    {
        "key": "organizational_skills",
        "label": "Organizational skills",
        "description": "Structures and prioritizes work effectively.",
        "data_signals": [],
    },
    {
        "key": "technical_knowledge",
        "label": "Technical knowledge",
        "description": "Demonstrates command of the relevant technical domain.",
        "data_signals": [],
    },
    {
        "key": "good_judgment",
        "label": "Good judgment",
        "description": "Makes sound decisions with the information at hand.",
        "data_signals": [],
    },
    {
        "key": "creativity",
        "label": "Creativity",
        "description": "Generates novel and useful ideas or approaches.",
        "data_signals": [],
    },
    {
        # Issue #79 — "Analyzes problems effectively".
        "key": "analyzes_problems_effectively",
        "label": "Analyzes problems effectively",
        "description": "Breaks down and reasons through complex or unclear problems.",
        "data_signals": [
            {
                "source": "code.swecha.org",
                "description": (
                    "Quality of issue write-ups (root-cause analysis, reproduction steps) and "
                    "structured debugging visible across commit history on an issue."
                ),
                "available": True,
            },
            {
                "source": "learning.swecha.org",
                "description": "Problem-solving assessment scores (pending Moodle integration, #58).",
                "available": False,
            },
        ],
    },
    {
        "key": "self_reliance",
        "label": "Self-reliance",
        "description": "Works independently and resourcefully.",
        "data_signals": [],
    },
    {
        "key": "oral_communication",
        "label": "Oral communication",
        "description": "Communicates clearly in speech and discussion.",
        "data_signals": [],
    },
    {
        "key": "written_communication",
        "label": "Written communication",
        "description": "Communicates clearly in writing.",
        "data_signals": [],
    },
    {
        "key": "professional_attitude",
        "label": "Professional attitude",
        "description": "Maintains a mature, respectful, professional demeanor.",
        "data_signals": [],
    },
    {
        "key": "professional_appearance",
        "label": "Professional appearance",
        "description": "Presents self appropriately for the setting.",
        "data_signals": [],
    },
    {
        "key": "punctuality",
        "label": "Punctuality",
        "description": "Is on time for commitments and deadlines.",
        "data_signals": [],
    },
    {
        "key": "time_management",
        "label": "Time management",
        "description": "Uses available time efficiently.",
        "data_signals": [],
    },
)

# Accepted ``parameter_key`` values, in rubric order. Kept as a plain tuple so
# it can be used directly in validation and ``dict.fromkeys`` helpers.
SUPERVISOR_EVALUATION_PARAMETERS: tuple[str, ...] = tuple(
    parameter["key"] for parameter in SUPERVISOR_EVALUATION_PARAMETER_METADATA
)

_METADATA_BY_KEY: dict[str, ParameterMetadata] = {
    parameter["key"]: parameter for parameter in SUPERVISOR_EVALUATION_PARAMETER_METADATA
}


def is_valid_parameter_key(key: str) -> bool:
    """Return ``True`` if ``key`` is an accepted rubric ``parameter_key``."""
    return key in _METADATA_BY_KEY


def get_parameter_metadata(key: str) -> ParameterMetadata:
    """Return the metadata for a single rubric parameter.

    Raises ``KeyError`` if the key is not part of the rubric.
    """
    return _METADATA_BY_KEY[key]


def parameter_label(key: str) -> str:
    """Return the human-facing label for a rubric ``parameter_key``.

    Falls back to the key itself for keys that are not part of the rubric.
    """
    metadata = _METADATA_BY_KEY.get(key)
    return metadata["label"] if metadata else key


def list_parameter_metadata() -> list[ParameterMetadata]:
    """Return the full ordered rubric metadata for read-only display."""
    return list(SUPERVISOR_EVALUATION_PARAMETER_METADATA)
