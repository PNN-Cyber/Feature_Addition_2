import pytest
from pydantic import ValidationError

# pyrefly: ignore [missing-import]
from app.schemas.supervisor_evaluation import SupervisorEvaluationPayload
from internship_activity_tracker.application.exceptions import AppError
from internship_activity_tracker.application.supervisor_evaluation_constants import (
    SUPERVISOR_EVALUATION_PARAMETERS,
    SUPERVISOR_EVALUATION_RATING_VALUES,
)
from internship_activity_tracker.application.supervisor_evaluation_service import _validate_ratings


def test_shows_initiative_parameter_definition() -> None:
    assert SUPERVISOR_EVALUATION_PARAMETERS == {"shows_initiative": "Shows initiative"}
    assert SUPERVISOR_EVALUATION_RATING_VALUES == {
        "needs_improvement",
        "satisfactory",
        "good",
        "excellent",
    }


def test_schema_accepts_all_four_ratings() -> None:
    for rating in SUPERVISOR_EVALUATION_RATING_VALUES:
        payload = SupervisorEvaluationPayload(ratings=[{"parameter_key": "shows_initiative", "rating": rating}])
        assert payload.ratings[0].rating == rating


def test_schema_rejects_unknown_parameter() -> None:
    with pytest.raises(ValidationError):
        SupervisorEvaluationPayload(ratings=[{"parameter_key": "unknown", "rating": "good"}])


def test_service_requires_shows_initiative() -> None:
    with pytest.raises(AppError, match="Missing supervisor evaluation rating"):
        _validate_ratings([])
