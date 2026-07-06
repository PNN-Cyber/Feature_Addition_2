import os
from datetime import date

import pytest
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

from internship_activity_tracker.application import team_coordinator_service
from internship_activity_tracker.application.exceptions import ForbiddenError
from internship_activity_tracker.infrastructure.database import Base
from internship_activity_tracker.infrastructure.models import Batch, Team, User

pytestmark = pytest.mark.usefixtures("session")


@pytest.fixture()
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


def _make_admin(session, username: str = "admin") -> User:
    user = User(name="Admin", corpus_username=username, role="admin")
    session.add(user)
    session.flush()
    return user


def _make_intern(session, username: str, batch: Batch, team: Team) -> User:
    user = User(name=username, corpus_username=username, role="intern", batch_id=batch.id, team_id=team.id)
    session.add(user)
    session.flush()
    return user


def _make_batch(session, name: str = "Batch A") -> Batch:
    batch = Batch(name=name)
    session.add(batch)
    session.flush()
    return batch


def _make_team(session, batch: Batch, name: str = "Team A") -> Team:
    team = Team(name=name, batch_id=batch.id, start_date=date.today().isoformat(), end_date=None, created_by=1)
    session.add(team)
    session.flush()
    return team


def test_designate_team_coordinator_replaces_previous_active_one(session):
    admin = _make_admin(session, "admin1")
    batch = _make_batch(session)
    team = _make_team(session, batch, "Team A")
    first = _make_intern(session, "first", batch, team)
    second = _make_intern(session, "second", batch, team)

    team_coordinator_service.designate_team_coordinator(session, admin, team.id, first.id)
    team_coordinator_service.designate_team_coordinator(session, admin, team.id, second.id)

    active = team_coordinator_service.list_team_coordinators(session, admin, team.id, active_only=True)
    assert len(active) == 1
    assert active[0]["user_id"] == second.id


def test_revoke_team_coordinator_marks_record_inactive(session):
    admin = _make_admin(session, "admin2")
    batch = _make_batch(session, "Batch B")
    team = _make_team(session, batch, "Team B")
    intern = _make_intern(session, "intern", batch, team)

    team_coordinator_service.designate_team_coordinator(session, admin, team.id, intern.id)
    team_coordinator_service.revoke_team_coordinator(session, admin, team.id, intern.id)

    active = team_coordinator_service.list_team_coordinators(session, admin, team.id, active_only=True)
    assert active == []


def test_designate_team_coordinator_requires_team_membership(session):
    admin = _make_admin(session, "admin3")
    batch = _make_batch(session, "Batch C")
    team = _make_team(session, batch, "Team C")
    outsider = User(name="Outsider", corpus_username="outsider", role="intern", batch_id=batch.id, team_id=None)
    session.add(outsider)
    session.flush()

    with pytest.raises(ForbiddenError):
        team_coordinator_service.designate_team_coordinator(session, admin, team.id, outsider.id)
