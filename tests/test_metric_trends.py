from datetime import date, timedelta
from unittest.mock import MagicMock, patch

import pytest

from internship_activity_tracker.application.trend_service import compute_weekly_metrics_for_user, get_metric_trend
from internship_activity_tracker.infrastructure.models import User


@pytest.fixture
def mock_db_session():
    session = MagicMock()
    return session


@pytest.fixture
def mock_user():
    user = User()
    user.id = 1
    user.role = "intern"
    return user


def test_get_metric_trend_improving(mock_db_session):
    # Setup mock records
    mock_records = [
        MagicMock(value=10.0),  # current
        MagicMock(value=5.0),  # past 1
        MagicMock(value=5.0),  # past 2
    ]
    mock_db_session.execute.return_value.scalars.return_value.all.return_value = mock_records

    result = get_metric_trend(mock_db_session, 1, "test_metric")

    assert result["direction"] == "improving"
    assert result["current_value"] == 10.0
    assert result["rolling_average"] == 5.0


def test_get_metric_trend_declining(mock_db_session):
    # Setup mock records
    mock_records = [
        MagicMock(value=2.0),  # current
        MagicMock(value=5.0),  # past 1
        MagicMock(value=5.0),  # past 2
    ]
    mock_db_session.execute.return_value.scalars.return_value.all.return_value = mock_records

    result = get_metric_trend(mock_db_session, 1, "test_metric")

    assert result["direction"] == "declining"
    assert result["current_value"] == 2.0
    assert result["rolling_average"] == 5.0


def test_get_metric_trend_flat(mock_db_session):
    # Setup mock records
    mock_records = [
        MagicMock(value=5.0),  # current
        MagicMock(value=5.0),  # past 1
        MagicMock(value=5.0),  # past 2
    ]
    mock_db_session.execute.return_value.scalars.return_value.all.return_value = mock_records

    result = get_metric_trend(mock_db_session, 1, "test_metric")

    assert result["direction"] == "flat"
    assert result["current_value"] == 5.0
    assert result["rolling_average"] == 5.0


def test_get_metric_trend_empty(mock_db_session):
    mock_db_session.execute.return_value.scalars.return_value.all.return_value = []

    result = get_metric_trend(mock_db_session, 1, "test_metric")

    assert result["direction"] == "flat"
    assert result["current_value"] is None
    assert result["rolling_average"] is None


@patch("internship_activity_tracker.application.trend_service.get_batch_weekly_activity")
def test_compute_weekly_metrics_for_user(mock_get_activity, mock_db_session, mock_user):
    mock_response = MagicMock()
    # empty daily data
    mock_response.daily_data = {}
    mock_get_activity.return_value = [mock_response]

    mock_db_session.execute.return_value.scalar_one_or_none.return_value = None

    start = date.today()
    end = start + timedelta(days=7)

    compute_weekly_metrics_for_user(mock_db_session, MagicMock(), mock_user, start, end)

    # Check if session.add was called (4 metrics inserted)
    assert mock_db_session.add.call_count == 4
    assert mock_db_session.commit.called
