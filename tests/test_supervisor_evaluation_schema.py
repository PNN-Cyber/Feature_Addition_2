from types import SimpleNamespace

import pytest
from pydantic import ValidationError

from app.schemas.supervisor_evaluations import PARAMETER_KEYS, SupervisorEvaluationPayload
from internship_activity_tracker.application.serializers import supervisor_evaluation_to_dict


def _ratings(value: str = "good") -> dict[str, str]:
    return dict.fromkeys(PARAMETER_KEYS, value)


def test_payload_accepts_shows_good_judgment_parameter():
    payload = SupervisorEvaluationPayload(user_id=1, ratings=_ratings())

    assert payload.ratings["shows_good_judgment"] == "good"


def test_payload_rejects_unknown_parameter():
    ratings = _ratings()
    ratings["unknown_parameter"] = "good"

    with pytest.raises(ValidationError, match="Unknown supervisor evaluation parameters"):
        SupervisorEvaluationPayload(user_id=1, ratings=ratings)


def test_supervisor_evaluation_response_includes_shows_good_judgment_label():
    evaluation = SimpleNamespace(
        id=1,
        user_id=2,
        user=SimpleNamespace(
            name="Intern",
            corpus_username="intern",
            batch_id=3,
            batch=SimpleNamespace(name="Summer 2026"),
        ),
        evaluated_by=4,
        evaluator=SimpleNamespace(name="Mentor", corpus_username="mentor"),
        overall_performance="good",
        additional_comments=None,
        ratings=[
            SimpleNamespace(parameter_key="shows_good_judgment", rating="excellent"),
        ],
        evaluated_at=None,
    )

    result = supervisor_evaluation_to_dict(evaluation)

    assert result["ratings"]["shows_good_judgment"] == "excellent"
    assert result["rating_parameters"] == [
        {
            "parameter_key": "shows_good_judgment",
            "label": "Shows good judgment",
            "rating": "excellent",
        }
    ]
