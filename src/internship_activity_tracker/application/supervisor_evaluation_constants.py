"""Supervisor evaluation parameters and rating values."""

SUPERVISOR_EVALUATION_PARAMETERS: dict[str, str] = {
    "shows_initiative": "Shows initiative",
}

SUPERVISOR_EVALUATION_PARAMETER_KEYS: list[str] = list(SUPERVISOR_EVALUATION_PARAMETERS)

SUPERVISOR_EVALUATION_RATING_VALUES: frozenset[str] = frozenset(
    {"needs_improvement", "satisfactory", "good", "excellent"}
)
