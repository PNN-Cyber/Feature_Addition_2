import os

import pytest
from sqlalchemy import create_engine, text
from sqlalchemy.orm import sessionmaker

from internship_activity_tracker.application.allotment_service import (
    compute_allotment,
    create_opening,
    finalize_allotment,
    list_my_preferences,
    submit_preferences,
)
from internship_activity_tracker.application.auth_service import sync_user_from_corpus
from internship_activity_tracker.application.batch_service import create_batch
from internship_activity_tracker.application.exceptions import ConflictError
from internship_activity_tracker.application.user_service import set_self_batch
from internship_activity_tracker.infrastructure.database import Base
from internship_activity_tracker.infrastructure.models import Team, TeamMembership, User

pytestmark = pytest.mark.usefixtures("session")


@pytest.fixture()
def session():
    url = os.environ["DATABASE_URL"]
    engine = create_engine(url)
    Base.metadata.drop_all(engine)
    Base.metadata.create_all(engine)
    with engine.begin() as conn:
        conn.execute(
            text(
                "CREATE TABLE skill_assessments ("
                "id SERIAL PRIMARY KEY, "
                "user_id INTEGER NOT NULL, "
                "phase VARCHAR NOT NULL, "
                "skill_name VARCHAR NOT NULL, "
                "proficiency NUMERIC NOT NULL)"
            )
        )
    factory = sessionmaker(bind=engine, expire_on_commit=False)
    db = factory()
    yield db
    db.close()
    Base.metadata.drop_all(engine)
    engine.dispose()


@pytest.fixture()
def admin(session):
    user = User(name="Admin", corpus_username="admin", role="admin")
    session.add(user)
    session.flush()
    return user


def _make_batch(session, admin):
    return create_batch(session, admin, name="Batch X", start_date="2026-01-01", end_date="2026-12-31")


def _make_intern(session, batch, username):
    user = sync_user_from_corpus(session, {"username": username, "full_name": username.title()})
    set_self_batch(session, user, batch["id"])
    return user


def _rate(session, user, skill, proficiency):
    session.execute(
        text(
            "INSERT INTO skill_assessments (user_id, phase, skill_name, proficiency) "
            "VALUES (:user_id, 'baseline', :skill, :proficiency)"
        ),
        {"user_id": user.id, "skill": skill, "proficiency": proficiency},
    )


def test_intern_can_replace_ranked_preferences(session, admin):
    batch = _make_batch(session, admin)
    intern = _make_intern(session, batch, "alice")
    frontend = create_opening(session, admin, batch_id=batch["id"], title="Frontend", capacity=2)
    backend = create_opening(session, admin, batch_id=batch["id"], title="Backend", capacity=2)

    submit_preferences(session, intern, opening_ids=[frontend["id"], backend["id"]])
    submit_preferences(session, intern, opening_ids=[backend["id"], frontend["id"]])

    prefs = list_my_preferences(session, intern)
    assert [pref["opening_id"] for pref in prefs] == [backend["id"], frontend["id"]]
    assert [pref["rank"] for pref in prefs] == [1, 2]


def test_matching_respects_capacity_and_skill_fit(session, admin):
    batch = _make_batch(session, admin)
    alice = _make_intern(session, batch, "alice")
    bob = _make_intern(session, batch, "bob")
    frontend = create_opening(
        session,
        admin,
        batch_id=batch["id"],
        title="Frontend",
        required_skills=["React"],
        capacity=1,
    )
    backend = create_opening(session, admin, batch_id=batch["id"], title="Backend", required_skills=["Python"], capacity=1)
    _rate(session, alice, "React", 5)
    _rate(session, alice, "Python", 1)
    _rate(session, bob, "React", 2)
    _rate(session, bob, "Python", 5)
    submit_preferences(session, alice, opening_ids=[frontend["id"], backend["id"]])
    submit_preferences(session, bob, opening_ids=[frontend["id"], backend["id"]])

    results = compute_allotment(session, admin, batch_id=batch["id"])
    by_user = {result["user_id"]: result for result in results}

    assert by_user[alice.id]["opening_id"] == frontend["id"]
    assert by_user[bob.id]["opening_id"] == backend["id"]
    assert by_user[bob.id]["matched_preference_rank"] == 2


def test_finalize_applies_results_through_team_membership(session, admin):
    batch = _make_batch(session, admin)
    intern = _make_intern(session, batch, "alice")
    opening = create_opening(session, admin, batch_id=batch["id"], title="Platform", capacity=1)
    submit_preferences(session, intern, opening_ids=[opening["id"]])

    results = finalize_allotment(session, admin, batch_id=batch["id"])

    team = session.query(Team).filter_by(name="Platform").one()
    membership = session.query(TeamMembership).filter_by(user_id=intern.id, team_id=team.id, left_at=None).one()
    assert results[0]["opening_id"] == opening["id"]
    assert session.get(User, intern.id).team_id == team.id
    assert membership.joined_at


def test_cannot_change_preferences_after_finalization(session, admin):
    batch = _make_batch(session, admin)
    intern = _make_intern(session, batch, "alice")
    opening = create_opening(session, admin, batch_id=batch["id"], title="Platform", capacity=1)
    submit_preferences(session, intern, opening_ids=[opening["id"]])
    finalize_allotment(session, admin, batch_id=batch["id"])

    with pytest.raises(ConflictError, match="finalized"):
        submit_preferences(session, intern, opening_ids=[opening["id"]])
