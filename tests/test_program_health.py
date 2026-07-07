import os
from unittest.mock import MagicMock, patch

import pytest
from sqlalchemy import create_engine, text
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


def test_mentor_faculty_engagement_consistency_missing_tables(session):
    batch = Batch(name="Summer 2026", start_date="2026-06-01", end_date="2026-08-31")
    session.add(batch)
    session.flush()

    intern = User(name="Alice", role="intern", batch_id=batch.id, corpus_username="alice_corp")
    session.add(intern)
    session.flush()

    res = program_health_service.calculate_mentor_faculty_engagement_consistency(
        session,
        "batch",
        batch.id,
        period_start="2026-06-01",
        period_end="2026-06-30",
    )

    assert res["mentor_faculty_engagement_consistency"] == 0.0
    details = res["signals"]["details"]
    assert details["mentor_approval_turnaround_consistency"]["status"] == "unavailable"
    assert details["faculty_approval_turnaround_consistency"]["status"] == "unavailable"
    assert details["faculty_site_visit_consistency"]["status"] == "unavailable"


def test_mentor_faculty_engagement_consistency_uses_internal_signals(session):
    batch = Batch(name="Summer 2026", start_date="2026-06-01", end_date="2026-08-31")
    session.add(batch)
    session.flush()

    intern1 = User(name="Alice", role="intern", batch_id=batch.id, corpus_username="alice_corp")
    intern2 = User(name="Bob", role="intern", batch_id=batch.id, corpus_username="bob_corp")
    session.add_all([intern1, intern2])
    session.flush()

    session.execute(
        text(
            """
            CREATE TEMPORARY TABLE worklog_mentor_approvals (
                id SERIAL PRIMARY KEY,
                mentor_id INTEGER NOT NULL,
                intern_id INTEGER NOT NULL,
                submitted_at TIMESTAMP NOT NULL,
                approved_at TIMESTAMP NOT NULL,
                status VARCHAR NOT NULL
            )
            """
        )
    )
    session.execute(
        text(
            """
            CREATE TEMPORARY TABLE worklog_faculty_approvals (
                id SERIAL PRIMARY KEY,
                faculty_id INTEGER NOT NULL,
                intern_id INTEGER NOT NULL,
                submitted_at TIMESTAMP NOT NULL,
                approved_at TIMESTAMP NOT NULL,
                status VARCHAR NOT NULL
            )
            """
        )
    )
    session.execute(
        text(
            """
            CREATE TEMPORARY TABLE faculty_site_visits (
                id SERIAL PRIMARY KEY,
                faculty_id INTEGER NOT NULL,
                intern_id INTEGER NOT NULL,
                visit_date TIMESTAMP NOT NULL
            )
            """
        )
    )
    session.execute(
        text(
            """
            INSERT INTO worklog_mentor_approvals
                (mentor_id, intern_id, submitted_at, approved_at, status)
            VALUES
                (10, :intern1, '2026-06-01 09:00:00', '2026-06-01 13:00:00', 'approved'),
                (10, :intern2, '2026-06-02 09:00:00', '2026-06-02 13:00:00', 'approved'),
                (11, :intern1, '2026-06-03 09:00:00', '2026-06-03 13:00:00', 'approved')
            """
        ),
        {"intern1": intern1.id, "intern2": intern2.id},
    )
    session.execute(
        text(
            """
            INSERT INTO worklog_faculty_approvals
                (faculty_id, intern_id, submitted_at, approved_at, status)
            VALUES
                (20, :intern1, '2026-06-01 09:00:00', '2026-06-01 21:00:00', 'approved'),
                (20, :intern2, '2026-06-02 09:00:00', '2026-06-02 21:00:00', 'approved'),
                (21, :intern1, '2026-06-03 09:00:00', '2026-06-03 21:00:00', 'approved')
            """
        ),
        {"intern1": intern1.id, "intern2": intern2.id},
    )
    session.execute(
        text(
            """
            INSERT INTO faculty_site_visits (faculty_id, intern_id, visit_date)
            VALUES
                (20, :intern1, '2026-06-05 10:00:00'),
                (21, :intern2, '2026-06-06 10:00:00')
            """
        ),
        {"intern1": intern1.id, "intern2": intern2.id},
    )
    session.flush()

    res = program_health_service.calculate_mentor_faculty_engagement_consistency(
        session,
        "batch",
        batch.id,
        period_start="2026-06-01",
        period_end="2026-06-30",
    )

    assert res["mentor_faculty_engagement_consistency"] > 0.9
    assert res["signals"]["details"]["mentor_approval_turnaround_consistency"]["approval_count"] == 3
    assert res["signals"]["details"]["faculty_approval_turnaround_consistency"]["approval_count"] == 3
    assert res["signals"]["details"]["faculty_site_visit_consistency"]["visit_count"] == 2


def test_record_mentor_faculty_engagement_consistency_snapshot(session):
    batch = Batch(name="Summer 2026", start_date="2026-06-01", end_date="2026-08-31")
    session.add(batch)
    session.flush()

    snapshot = program_health_service.record_program_health_snapshot(
        session,
        None,
        None,
        "batch",
        batch.id,
        metric_key="mentor_faculty_engagement_consistency",
    )

    assert snapshot.metric_key == "mentor_faculty_engagement_consistency"
    assert snapshot.metric_value == 0.0


def test_invalid_metric_key_raises(session):
    with pytest.raises(ValueError, match="Invalid metric_key"):
        program_health_service.get_program_health_snapshots(session, metric_key="unknown_metric")


def test_invalid_metric_key_record_raises(session):
    with pytest.raises(ValueError, match="Invalid metric_key"):
        program_health_service.record_program_health_snapshot(
            session,
            None,
            None,
            "org",
            metric_key="unknown_metric",
        )
