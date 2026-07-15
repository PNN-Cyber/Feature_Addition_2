from __future__ import annotations

from datetime import date, timedelta

import pytest
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

from internship_activity_tracker.application.exceptions import ConflictError, ForbiddenError
from internship_activity_tracker.application.milestone_service import (
    calculate_milestone_metrics,
    change_task_status,
    close_milestone,
    create_milestone,
    create_task,
    dashboard,
    delete_task,
    get_milestone,
    update_milestone,
    update_task,
)
from internship_activity_tracker.infrastructure.database import Base
from internship_activity_tracker.infrastructure.models import Batch, MentorBatch, Milestone, User


@pytest.fixture()
def session():
    engine = create_engine("sqlite+pysqlite:///:memory:")
    Base.metadata.create_all(engine)
    factory = sessionmaker(bind=engine, expire_on_commit=False)
    db = factory()
    yield db
    db.close()
    Base.metadata.drop_all(engine)
    engine.dispose()


def _user(session, name: str, role: str, **kwargs) -> User:
    user = User(name=name, corpus_username=name.lower().replace(" ", "_"), role=role, **kwargs)
    session.add(user)
    session.flush()
    return user


def _batch(session, name: str = "Summer 2026") -> Batch:
    batch = Batch(name=name, start_date="2026-07-01", end_date="2026-09-01")
    session.add(batch)
    session.flush()
    return batch


def _grant(session, mentor: User, batch: Batch) -> None:
    session.add(MentorBatch(mentor_id=mentor.id, batch_id=batch.id))
    session.flush()


def _setup(session):
    batch = _batch(session)
    admin = _user(session, "Admin", "admin")
    mentor = _user(session, "Mentor", "mentor")
    intern = _user(session, "Intern", "intern", batch_id=batch.id)
    _grant(session, mentor, batch)
    milestone = create_milestone(
        session,
        mentor,
        title="Week 1",
        description="Onboarding",
        week_number=1,
        start_date=date.today(),
        due_date=date.today() + timedelta(days=5),
        batch_id=batch.id,
        team_id=None,
    )
    return admin, mentor, intern, batch, milestone


def test_milestone_crud_and_duplicate_validation(session):
    _admin, mentor, _intern, batch, milestone = _setup(session)

    detail = get_milestone(session, mentor, milestone["id"])
    assert detail["title"] == "Week 1"
    assert detail["completion_percentage"] == 0

    updated = update_milestone(
        session,
        mentor,
        milestone["id"],
        title="Week 1 Updated",
        due_date=date.today() + timedelta(days=6),
    )
    assert updated["title"] == "Week 1 Updated"

    with pytest.raises(ConflictError, match="same week"):
        create_milestone(
            session,
            mentor,
            title="Week 1 Updated",
            description=None,
            week_number=1,
            start_date=date.today(),
            due_date=date.today() + timedelta(days=7),
            batch_id=batch.id,
            team_id=None,
        )

    closed = close_milestone(session, mentor, milestone["id"])
    assert closed["status"] == "closed"


def test_task_crud_status_updates_and_completion_percentage(session):
    _admin, mentor, intern, _batch, milestone = _setup(session)
    task = create_task(
        session,
        mentor,
        milestone["id"],
        title="Submit PR",
        description=None,
        assigned_to=intern.id,
        estimated_hours=3,
    )
    assert task["status"] == "pending"

    updated = update_task(session, mentor, task["id"], title="Submit first PR", estimated_hours=4)
    assert updated["title"] == "Submit first PR"

    completed = change_task_status(session, intern, task["id"], status="completed")
    assert completed["status"] == "completed"
    assert completed["completed_at"]

    detail = get_milestone(session, mentor, milestone["id"])
    assert detail["completed_tasks"] == 1
    assert detail["total_tasks"] == 1
    assert detail["completion_percentage"] == 100

    incomplete = change_task_status(session, intern, task["id"], status="pending")
    assert incomplete["status"] == "pending"
    assert incomplete["completed_at"] == ""

    delete_task(session, mentor, task["id"])
    detail = get_milestone(session, mentor, milestone["id"])
    assert detail["total_tasks"] == 0


def test_completion_overdue_and_at_risk_calculation(session):
    batch = _batch(session)
    mentor = _user(session, "Mentor", "mentor")
    intern = _user(session, "Intern", "intern", batch_id=batch.id)
    _grant(session, mentor, batch)

    overdue = Milestone(
        title="Overdue",
        week_number=2,
        start_date=date.today() - timedelta(days=10),
        due_date=date.today() - timedelta(days=1),
        batch_id=batch.id,
        status="active",
    )
    at_risk = Milestone(
        title="Risk",
        week_number=3,
        start_date=date.today(),
        due_date=date.today() + timedelta(days=1),
        batch_id=batch.id,
        status="active",
    )
    session.add_all([overdue, at_risk])
    session.flush()
    create_task(
        session, mentor, overdue.id, title="Late task", description=None, assigned_to=intern.id, estimated_hours=None
    )
    create_task(
        session, mentor, at_risk.id, title="Risk task", description=None, assigned_to=intern.id, estimated_hours=None
    )

    assert calculate_milestone_metrics(overdue)["deadline_status"] == "Overdue"
    risk_metrics = calculate_milestone_metrics(at_risk)
    assert risk_metrics["deadline_status"] == "At Risk"
    assert risk_metrics["completion_percentage"] == 0


def test_dashboard_intern_performance_summary(session):
    _admin, mentor, intern, _batch, milestone = _setup(session)
    task_one = create_task(
        session,
        mentor,
        milestone["id"],
        title="Task 1",
        description=None,
        assigned_to=intern.id,
        estimated_hours=None,
    )
    create_task(
        session,
        mentor,
        milestone["id"],
        title="Task 2",
        description=None,
        assigned_to=intern.id,
        estimated_hours=None,
    )
    change_task_status(session, intern, task_one["id"], status="completed")

    data = dashboard(session, mentor)
    assert data["total_milestones"] == 1
    assert data["open_milestones"] == 1
    assert data["completion_percentage"] == 50
    assert data["weekly_progress"][0]["completion_percentage"] == 50
    assert data["intern_performance"] == [
        {
            "intern_id": intern.id,
            "intern_name": "Intern",
            "completed_tasks": 1,
            "total_tasks": 2,
            "completion_percentage": 50,
            "deadline_status": "On Track",
            "overdue": False,
        }
    ]


def test_intern_cannot_manage_milestones_or_other_tasks(session):
    _admin, mentor, intern, batch, milestone = _setup(session)
    other = _user(session, "Other Intern", "intern", batch_id=batch.id)
    task = create_task(
        session,
        mentor,
        milestone["id"],
        title="Owned task",
        description=None,
        assigned_to=intern.id,
        estimated_hours=None,
    )

    with pytest.raises(ForbiddenError):
        create_milestone(
            session,
            intern,
            title="Nope",
            description=None,
            week_number=2,
            start_date=date.today(),
            due_date=date.today(),
            batch_id=batch.id,
            team_id=None,
        )

    with pytest.raises(ForbiddenError):
        change_task_status(session, other, task["id"], status="completed")
