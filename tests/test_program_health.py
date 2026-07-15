import os
from unittest.mock import MagicMock, patch

import pytest
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

from internship_activity_tracker.application import program_health_service
from internship_activity_tracker.application.exceptions import NotFoundError
from internship_activity_tracker.infrastructure.database import Base
from internship_activity_tracker.infrastructure.models import Batch, User
from internship_activity_tracker.services.weekly_performance.models import (
    WeeklyActivity,
)


@pytest.fixture
def session():
    url = os.environ["DATABASE_URL"]
    engine = create_engine(url)
    Base.metadata.drop_all(engine)
    Base.metadata.create_all(engine)
    factory = sessionmaker(bind=engine, expire_on_commit=False)
    db = factory()
    yield db
    db.close()
    Base.metadata.drop_all(engine)
    engine.dispose()


def test_calculate_sustained_engagement_rate_empty(session):
    batch = Batch(name="Summer 2026", start_date="2026-06-01", end_date="2026-08-31")
    session.add(batch)
    session.flush()

    res = program_health_service.calculate_sustained_engagement_rate(session, None, None, "batch", batch.id)

    assert res["sustained_engagement_rate"] == 1.0
    assert res["total_interns"] == 0
    assert res["scope_type"] == "batch"
    assert res["scope_id"] == batch.id


def test_calculate_sustained_engagement_rate_nonexistent_batch(session):
    with pytest.raises(NotFoundError):
        program_health_service.calculate_sustained_engagement_rate(session, None, None, "batch", 9999)


def test_calculate_sustained_engagement_rate_invalid_scope(session):
    with pytest.raises(ValueError, match="Invalid scope_type"):
        program_health_service.calculate_sustained_engagement_rate(session, None, None, "invalid")


def test_calculate_sustained_engagement_rate_invalid_dates(session):
    batch = Batch(name="Summer 2026", start_date="2026-06-01", end_date="2026-08-31")
    session.add(batch)
    session.flush()

    with pytest.raises(ValueError, match="period_start must be before or equal to period_end"):
        program_health_service.calculate_sustained_engagement_rate(
            session,
            None,
            None,
            "batch",
            batch.id,
            period_start="2026-08-01",
            period_end="2026-07-01",
        )


@patch("internship_activity_tracker.application.program_health_service.aggregate_batch_interns")
@patch("internship_activity_tracker.application.standup_service.get_standup_analytics")
def test_calculate_sustained_engagement_rate_with_interns(mock_standup, mock_gitlab, session):
    batch = Batch(name="Summer 2026", start_date="2026-06-01", end_date="2026-08-31")
    session.add(batch)
    session.flush()

    intern1 = User(
        name="Alice",
        role="intern",
        batch_id=batch.id,
        gitlab_username="alice_gl",
        corpus_username="alice_corp",
    )
    intern2 = User(
        name="Bob",
        role="intern",
        batch_id=batch.id,
        gitlab_username="bob_gl",
        corpus_username="bob_corp",
    )
    session.add_all([intern1, intern2])
    session.flush()

    alice_act = WeeklyActivity(
        intern_name="Alice",
        gitlab_username="alice_gl",
        corpus_uid="alice_corp",
        daily_data={
            "2026-08-20": {
                "gitlab": {
                    "commits": 1,
                    "mrs": 0,
                    "issues": 0,
                    "time_spent_seconds": 3600,
                    "mrs_open_time": 0,
                    "mrs_merged_time": 0,
                    "issues_open_time": 0,
                    "issues_closed_time": 0,
                    "active_hours": [],
                    "events_by_hour": {},
                },
                "corpus": {"audio_urls": []},
            }
        },
    )

    bob_act = WeeklyActivity(
        intern_name="Bob",
        gitlab_username="bob_gl",
        corpus_uid="bob_corp",
        daily_data={
            "2026-06-15": {
                "gitlab": {
                    "commits": 1,
                    "mrs": 0,
                    "issues": 0,
                    "time_spent_seconds": 3600,
                    "mrs_open_time": 0,
                    "mrs_merged_time": 0,
                    "issues_open_time": 0,
                    "issues_closed_time": 0,
                    "active_hours": [],
                    "events_by_hour": {},
                },
                "corpus": {"audio_urls": []},
            }
        },
    )

    mock_gitlab.return_value = [alice_act, bob_act]

    mock_standup.return_value = {
        "intern_daily_totals": {
            "alice_corp": {"2026-06-15": 10, "2026-08-20": 10},
            "bob_corp": {"2026-06-15": 10},
        }
    }

    res = program_health_service.calculate_sustained_engagement_rate(session, MagicMock(), "token", "batch", batch.id)

    assert res["total_interns"] == 2
    assert res["signals"]["gitlab_persistence"] == 0.5
    assert res["signals"]["standup_persistence"] == 0.5
    assert res["signals"]["course_persistence"] is None
    assert res["signals"]["details"]["course_persistence"]["status"] == "unavailable"
    assert res["signals"]["approval_rate"] == 0.8
    assert res["signals"]["attrition_adjustment"] == 1.0


def test_snapshots_recording_and_fetching(session):
    batch = Batch(name="Summer 2026", start_date="2026-06-01", end_date="2026-08-31")
    session.add(batch)
    session.flush()

    intern = User(
        name="Alice",
        role="intern",
        batch_id=batch.id,
        gitlab_username="alice_gl",
        corpus_username="alice_corp",
    )
    session.add(intern)
    session.flush()

    snapshot = program_health_service.record_program_health_snapshot(session, None, None, "batch", batch.id)

    assert snapshot.id is not None
    assert snapshot.scope_type == "batch"
    assert snapshot.scope_id == batch.id
    assert snapshot.metric_key == "sustained_engagement_rate"
    assert snapshot.metric_value == 0.8233

    snapshots = program_health_service.get_program_health_snapshots(session, scope_type="batch", scope_id=batch.id)
    assert len(snapshots) == 1
    assert snapshots[0].id == snapshot.id


def test_invalid_metric_key_raises(session):
    with pytest.raises(ValueError, match="Invalid metric_key"):
        program_health_service.get_program_health_snapshots(session, metric_key="unknown_metric")
