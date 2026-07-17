import os

import pytest
from sqlalchemy import create_engine, select
from sqlalchemy.orm import sessionmaker

from internship_activity_tracker.application.prune_service import prune_to_single_user
from internship_activity_tracker.infrastructure.database import Base
from internship_activity_tracker.infrastructure.models import Batch, Team, TeamMembership, User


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


def test_prune_to_single_user_keeps_target_history_and_prunes_unrelated_structure(session):
    old_batch = Batch(name="Old Batch", date="2026-01-01", start_date="2026-01-01", end_date="2026-02-01")
    current_batch = Batch(name="Current Batch", date="2026-02-02", start_date="2026-02-02", end_date=None)
    unrelated_batch = Batch(name="Unrelated Batch", date="2026-03-03", start_date="2026-03-03", end_date=None)
    session.add_all([old_batch, current_batch, unrelated_batch])
    session.flush()

    old_team = Team(name="Old Team", batch_id=old_batch.id, start_date="2026-01-01", end_date="2026-02-01")
    current_team = Team(name="Current Team", batch_id=current_batch.id, start_date="2026-02-02", end_date=None)
    unrelated_team = Team(name="Unrelated Team", batch_id=unrelated_batch.id, start_date="2026-03-03", end_date=None)
    session.add_all([old_team, current_team, unrelated_team])
    session.flush()

    target_user = User(
        name="Target User",
        corpus_username="target",
        email="target@example.com",
        role="admin",
        batch_id=current_batch.id,
        team_id=current_team.id,
    )
    other_intern = User(
        name="Other Intern",
        corpus_username="other",
        email="other@example.com",
        role="intern",
        batch_id=unrelated_batch.id,
        team_id=unrelated_team.id,
    )
    other_admin = User(
        name="Other Admin",
        corpus_username="other_admin",
        email="other-admin@example.com",
        role="admin",
        batch_id=None,
        team_id=None,
    )
    session.add_all([target_user, other_intern, other_admin])
    session.flush()

    session.add_all(
        [
            TeamMembership(user_id=target_user.id, team_id=old_team.id, joined_at="2026-01-01", left_at="2026-02-01"),
            TeamMembership(user_id=target_user.id, team_id=current_team.id, joined_at="2026-02-02", left_at=None),
            TeamMembership(user_id=other_intern.id, team_id=unrelated_team.id, joined_at="2026-03-03", left_at=None),
        ]
    )
    session.flush()

    summary = prune_to_single_user(session, corpus_username="target")

    remaining_users = session.scalars(select(User).order_by(User.id)).all()
    remaining_teams = session.scalars(select(Team).order_by(Team.name)).all()
    remaining_batches = session.scalars(select(Batch).order_by(Batch.name)).all()
    remaining_memberships = session.scalars(select(TeamMembership).order_by(TeamMembership.joined_at)).all()

    assert summary.kept_corpus_username == "target"
    assert summary.deleted_users == 2
    assert summary.remaining_users == 1
    assert summary.remaining_teams == 2
    assert summary.remaining_batches == 2
    assert summary.remaining_memberships == 2

    assert [user.corpus_username for user in remaining_users] == ["target"]
    assert [team.name for team in remaining_teams] == ["Current Team", "Old Team"]
    assert [batch.name for batch in remaining_batches] == ["Current Batch", "Old Batch"]
    assert [membership.user_id for membership in remaining_memberships] == [target_user.id, target_user.id]
