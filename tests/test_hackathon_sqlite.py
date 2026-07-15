"""Unit tests for hackathon lifecycle, phase tracking, and analytics (Issue #32).

Runs against an in-memory SQLite database to ensure clean, fast, and deterministic
test execution across all CI/CD pipeline environments.
"""

from __future__ import annotations

import pytest
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

from internship_activity_tracker.application import hackathon_service
from internship_activity_tracker.application.exceptions import ConflictError, ForbiddenError
from internship_activity_tracker.infrastructure.database import Base
from internship_activity_tracker.infrastructure.models import Batch, Team, User


@pytest.fixture()
def db_session():
    engine = create_engine("sqlite:///:memory:")
    Base.metadata.create_all(engine)
    factory = sessionmaker(bind=engine, expire_on_commit=False)
    session = factory()
    yield session
    session.close()
    engine.dispose()


@pytest.fixture()
def sample_users(db_session):
    admin = User(name="Admin User", corpus_username="admin1", role="admin")
    mentor = User(name="Mentor User", corpus_username="mentor1", role="mentor")
    intern1 = User(name="Alice Intern", corpus_username="alice1", role="intern")
    intern2 = User(name="Bob Intern", corpus_username="bob1", role="intern")
    db_session.add_all([admin, mentor, intern1, intern2])
    db_session.commit()
    return {"admin": admin, "mentor": mentor, "intern1": intern1, "intern2": intern2}


@pytest.fixture()
def sample_batch_and_team(db_session):
    batch = Batch(name="Summer 2025 Batch", start_date="2025-06-01")
    db_session.add(batch)
    db_session.flush()
    team = Team(name="AI Builders", batch_id=batch.id, start_date="2025-06-01")
    db_session.add(team)
    db_session.commit()
    return {"batch": batch, "team": team}


def test_create_hackathon_success(db_session, sample_users, sample_batch_and_team):
    """Test creating a new hackathon event with initial phases."""
    admin = sample_users["admin"]
    batch = sample_batch_and_team["batch"]
    phases = [
        {"name": "Ideation", "start_date": "2025-07-01", "end_date": "2025-07-05", "order_index": 1},
        {"name": "Prototype", "start_date": "2025-07-06", "end_date": "2025-07-10", "order_index": 2},
    ]

    hackathon = hackathon_service.create_hackathon(
        session=db_session,
        actor=admin,
        name="Swecha AI Hackathon 2025",
        batch_id=batch.id,
        start_date="2025-07-01",
        end_date="2025-07-15",
        phases=phases,
    )
    assert hackathon.id is not None
    assert hackathon.name == "Swecha AI Hackathon 2025"
    assert hackathon.batch_id == batch.id
    assert len(hackathon.phases) == 2


def test_create_hackathon_conflict(db_session, sample_users):
    """Test that creating a hackathon with a duplicate name raises ConflictError."""
    admin = sample_users["admin"]
    hackathon_service.create_hackathon(
        session=db_session, actor=admin, name="Duplicate Hackathon", start_date="2025-07-01", end_date="2025-07-10"
    )

    with pytest.raises(ConflictError, match="already exists"):
        hackathon_service.create_hackathon(
            session=db_session, actor=admin, name="Duplicate Hackathon", start_date="2025-07-11", end_date="2025-07-20"
        )


def test_create_hackathon_forbidden_role(db_session, sample_users):
    """Test that an intern cannot create a hackathon event."""
    intern = sample_users["intern1"]
    with pytest.raises(ForbiddenError, match="Mentor or admin access required"):
        hackathon_service.create_hackathon(
            session=db_session,
            actor=intern,
            name="Unauthorized Hackathon",
            start_date="2025-07-01",
            end_date="2025-07-05",
        )


def test_list_hackathons_filtering(db_session, sample_users, sample_batch_and_team):
    """Test listing all hackathons and filtering by batch ID."""
    admin = sample_users["admin"]
    batch = sample_batch_and_team["batch"]

    hackathon_service.create_hackathon(session=db_session, actor=admin, name="Global Hackathon")
    hackathon_service.create_hackathon(session=db_session, actor=admin, name="Batch Hackathon", batch_id=batch.id)

    all_hacks = hackathon_service.list_hackathons(session=db_session)
    assert len(all_hacks) == 2

    batch_hacks = hackathon_service.list_hackathons(session=db_session, batch_id=batch.id)
    assert len(batch_hacks) == 1
    assert batch_hacks[0].name == "Batch Hackathon"


def test_create_phase_success_and_order(db_session, sample_users):
    """Test dynamically adding phases to an existing hackathon with ordering."""
    mentor = sample_users["mentor"]
    hackathon = hackathon_service.create_hackathon(session=db_session, actor=mentor, name="Phase Test Hackathon")

    phase1 = hackathon_service.create_phase(
        session=db_session,
        actor=mentor,
        hackathon_id=hackathon.id,
        name="Phase 1: Concept",
        start_date="2025-08-01",
        end_date="2025-08-05",
        order_index=1,
    )
    phase2 = hackathon_service.create_phase(
        session=db_session,
        actor=mentor,
        hackathon_id=hackathon.id,
        name="Phase 2: Build",
        start_date="2025-08-06",
        end_date="2025-08-10",
        order_index=2,
    )
    assert phase1.order_index == 1
    assert phase2.order_index == 2
    assert phase1.hackathon_id == hackathon.id


def test_create_phase_conflict(db_session, sample_users):
    """Test that creating a phase with a duplicate name in the same hackathon raises ConflictError."""
    mentor = sample_users["mentor"]
    hackathon = hackathon_service.create_hackathon(session=db_session, actor=mentor, name="Unique Phases Hackathon")

    hackathon_service.create_phase(
        session=db_session,
        actor=mentor,
        hackathon_id=hackathon.id,
        name="Ideation",
        start_date="2025-08-01",
        end_date="2025-08-05",
    )

    with pytest.raises(ConflictError, match="already exists"):
        hackathon_service.create_phase(
            session=db_session,
            actor=mentor,
            hackathon_id=hackathon.id,
            name="Ideation",
            start_date="2025-08-06",
            end_date="2025-08-10",
        )


def test_create_submission_lifecycle(db_session, sample_users, sample_batch_and_team):
    """Test interns submitting project repositories to a specific phase."""
    mentor = sample_users["mentor"]
    intern1 = sample_users["intern1"]
    team = sample_batch_and_team["team"]

    hackathon = hackathon_service.create_hackathon(session=db_session, actor=mentor, name="Submission Hackathon")
    phase = hackathon_service.create_phase(
        session=db_session,
        actor=mentor,
        hackathon_id=hackathon.id,
        name="MVP Submission",
        start_date="2025-08-01",
        end_date="2025-08-10",
    )

    sub = hackathon_service.create_submission(
        session=db_session,
        actor=intern1,
        phase_id=phase.id,
        project_title="AI Activity Tracker Frontend",
        submission_url="https://code.swecha.org/intern1/tracker-ui",
        team_id=team.id,
        status="pending review",
    )
    assert sub.id is not None
    assert sub.project_title == "AI Activity Tracker Frontend"
    assert sub.status == "pending review"
    assert sub.user_id == intern1.id
    assert sub.team_id == team.id


def test_list_submissions_filtering(db_session, sample_users):
    """Test retrieving and filtering submissions by hackathon and phase ID."""
    admin = sample_users["admin"]
    intern1 = sample_users["intern1"]

    hackathon = hackathon_service.create_hackathon(session=db_session, actor=admin, name="Filter Hackathon")
    phase1 = hackathon_service.create_phase(
        session=db_session,
        actor=admin,
        hackathon_id=hackathon.id,
        name="Phase A",
        start_date="2025-08-01",
        end_date="2025-08-05",
    )
    phase2 = hackathon_service.create_phase(
        session=db_session,
        actor=admin,
        hackathon_id=hackathon.id,
        name="Phase B",
        start_date="2025-08-06",
        end_date="2025-08-10",
    )

    hackathon_service.create_submission(
        session=db_session, actor=intern1, phase_id=phase1.id, project_title="Project A", status="accepted"
    )
    hackathon_service.create_submission(
        session=db_session, actor=intern1, phase_id=phase2.id, project_title="Project B", status="rejected"
    )

    all_subs = hackathon_service.list_submissions(session=db_session, hackathon_id=hackathon.id)
    assert len(all_subs) == 2

    phase1_subs = hackathon_service.list_submissions(session=db_session, phase_id=phase1.id)
    assert len(phase1_subs) == 1
    assert phase1_subs[0].project_title == "Project A"


def test_hackathon_analytics_aggregation(db_session, sample_users):
    """Test phase-wise submission count calculations (accepted, rejected, pending, total)."""
    admin = sample_users["admin"]
    intern1 = sample_users["intern1"]
    intern2 = sample_users["intern2"]

    hackathon = hackathon_service.create_hackathon(session=db_session, actor=admin, name="Analytics Hackathon")
    phase = hackathon_service.create_phase(
        session=db_session,
        actor=admin,
        hackathon_id=hackathon.id,
        name="Prototype Phase",
        start_date="2025-08-01",
        end_date="2025-08-10",
        order_index=1,
    )

    # Add submissions with various statuses
    hackathon_service.create_submission(
        session=db_session, actor=intern1, phase_id=phase.id, project_title="Sub 1", status="accepted"
    )
    hackathon_service.create_submission(
        session=db_session, actor=intern2, phase_id=phase.id, project_title="Sub 2", status="rejected"
    )
    hackathon_service.create_submission(
        session=db_session, actor=intern1, phase_id=phase.id, project_title="Sub 3", status="pending review"
    )

    analytics = hackathon_service.get_hackathon_analytics(session=db_session, hackathon_id=hackathon.id)
    phase_stats = analytics["phases"][0]
    assert phase_stats["total_submissions"] == 3
    assert phase_stats["accepted"] == 1
    assert phase_stats["rejected"] == 1
    assert phase_stats["pending_review"] == 1


def test_hackathon_analytics_chart_and_table_fallback(db_session, sample_users):
    """Test exact chart data and table data formatting, including 0 submission fallback."""
    admin = sample_users["admin"]
    intern1 = sample_users["intern1"]

    phases = [
        {"name": "Ideation", "start_date": "2025-08-01", "end_date": "2025-08-05", "order_index": 1},
        {"name": "Finals", "start_date": "2025-08-06", "end_date": "2025-08-10", "order_index": 2},
    ]
    hackathon = hackathon_service.create_hackathon(
        session=db_session,
        actor=admin,
        name="Chart Test Hackathon",
        start_date="2025-08-01",
        end_date="2025-08-10",
        phases=phases,
    )

    ideation_phase = [p for p in hackathon.phases if p.name == "Ideation"][0]
    hackathon_service.create_submission(
        session=db_session, actor=intern1, phase_id=ideation_phase.id, project_title="Idea 1", status="accepted"
    )
    # Notice: Finals phase has 0 submissions

    analytics = hackathon_service.get_hackathon_analytics(session=db_session, hackathon_id=hackathon.id)

    # Verify chart formatting
    chart = analytics["chart_data"]
    assert chart["categories"] == ["Ideation", "Finals"]
    accepted_series = [s["data"] for s in chart["series"] if s["name"] == "Accepted"][0]
    assert accepted_series == [1, 0]  # Clean fallback to 0 for Finals

    # Verify table formatting
    table = analytics["table_data"]
    assert len(table) == 2
    assert table[1]["phase_name"] == "Finals"
    assert table[1]["total_submissions"] == 0
