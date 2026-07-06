import os

import pytest
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

from internship_activity_tracker.application.auth_service import sync_user_from_corpus
from internship_activity_tracker.application.batch_service import create_batch, set_team_change_enabled
from internship_activity_tracker.application.exceptions import ForbiddenError
from internship_activity_tracker.application.team_service import (
    create_my_team,
    create_team,
    get_team_detail,
    join_team,
    leave_team,
    list_teams,
)
from internship_activity_tracker.application.user_service import set_self_batch
from internship_activity_tracker.application.activity_point_service import (
    ACTIVITY_KEYS,
    assign_nba_attributes,
    create_activity_point_entry,
    evaluate_activity_point_entry,
    get_activity_coverage_for_batch,
    get_activity_coverage_for_user,
    get_nba_attributes,
)
from internship_activity_tracker.infrastructure.database import Base
from internship_activity_tracker.infrastructure.models import NBAGraduateAttribute, TeamMembership, User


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


def test_corpus_sync_defaults_to_intern(session):
    user = sync_user_from_corpus(
        session,
        {
            "username": "alice",
            "full_name": "Alice",
            "email": "alice@example.com",
            "institution_id": "1",
            "institution_name": "Swecha",
        },
    )
    assert user.role == "intern"


def test_corpus_sync_promotes_admin(session):
    user = sync_user_from_corpus(
        session,
        {
            "username": "admin-user",
            "full_name": "Admin User",
            "roles": ["admin"],
        },
    )
    assert user.role == "admin"


def test_intern_can_choose_batch_and_move_between_teams(session):
    admin = User(name="Admin", corpus_username="admin", role="admin")
    session.add(admin)
    session.flush()

    batch = create_batch(session, admin, name="Batch A", start_date="2026-01-01", end_date="2026-12-31")
    set_team_change_enabled(session, admin, batch["id"], enabled=True)
    intern = sync_user_from_corpus(session, {"username": "intern1", "full_name": "Intern One"})
    set_self_batch(session, intern, batch["id"])

    create_my_team(session, intern, name="Team One", batch_id=batch["id"])
    team_two = create_team(session, admin, name="Team Two", batch_id=batch["id"])
    join_team(session, intern, team_two["id"])
    leave_team(session, intern, team_two["id"])

    memberships = session.query(TeamMembership).filter(TeamMembership.user_id == intern.id).all()
    assert len(memberships) == 2
    # pyrefly: ignore [missing-attribute]
    assert session.get(User, intern.id).team_id is None


def test_intern_joins_team_in_other_batch_keeps_batch(session):
    admin = User(name="Admin", corpus_username="admin", role="admin")
    session.add(admin)
    session.flush()

    batch_a = create_batch(session, admin, name="Batch A", start_date="2026-01-01", end_date="2026-12-31")
    batch_b = create_batch(session, admin, name="Batch B", start_date="2026-01-01", end_date="2026-12-31")
    set_team_change_enabled(session, admin, batch_a["id"], enabled=True)
    set_team_change_enabled(session, admin, batch_b["id"], enabled=True)

    intern_a = sync_user_from_corpus(session, {"username": "alice", "full_name": "Alice"})
    set_self_batch(session, intern_a, batch_a["id"])
    intern_b = sync_user_from_corpus(session, {"username": "bob", "full_name": "Bob"})
    set_self_batch(session, intern_b, batch_b["id"])

    team = create_my_team(session, intern_a, name="Cross-Batch Team", batch_id=batch_a["id"])
    assert team["batch_id"] == batch_a["id"]

    join_team(session, intern_b, team["id"])

    intern_a_after = session.get(User, intern_a.id)
    intern_b_after = session.get(User, intern_b.id)

    assert intern_a_after.batch_id == batch_a["id"]
    assert intern_b_after.batch_id == batch_b["id"]


def test_team_has_members_from_multiple_batches(session):
    admin = User(name="Admin", corpus_username="admin", role="admin")
    session.add(admin)
    session.flush()

    batch_a = create_batch(session, admin, name="Batch A", start_date="2026-01-01", end_date="2026-12-31")
    batch_b = create_batch(session, admin, name="Batch B", start_date="2026-01-01", end_date="2026-12-31")
    set_team_change_enabled(session, admin, batch_a["id"], enabled=True)
    set_team_change_enabled(session, admin, batch_b["id"], enabled=True)

    intern_a = sync_user_from_corpus(session, {"username": "alice", "full_name": "Alice"})
    set_self_batch(session, intern_a, batch_a["id"])
    intern_b = sync_user_from_corpus(session, {"username": "bob", "full_name": "Bob"})
    set_self_batch(session, intern_b, batch_b["id"])

    team = create_my_team(session, intern_a, name="Mixed Batch Team", batch_id=batch_a["id"])
    join_team(session, intern_b, team["id"])

    detail = get_team_detail(session, intern_a, team["id"])
    usernames = {u["corpus_username"] for u in detail["users"]}
    assert "alice" in usernames
    assert "bob" in usernames


def test_intern_sees_all_teams_in_list(session):
    admin = User(name="Admin", corpus_username="admin", role="admin")
    session.add(admin)
    session.flush()

    batch_a = create_batch(session, admin, name="Batch A", start_date="2026-01-01", end_date="2026-12-31")
    batch_b = create_batch(session, admin, name="Batch B", start_date="2026-01-01", end_date="2026-12-31")
    set_team_change_enabled(session, admin, batch_a["id"], enabled=True)
    set_team_change_enabled(session, admin, batch_b["id"], enabled=True)

    intern_a = sync_user_from_corpus(session, {"username": "alice", "full_name": "Alice"})
    set_self_batch(session, intern_a, batch_a["id"])
    intern_b = sync_user_from_corpus(session, {"username": "bob", "full_name": "Bob"})
    set_self_batch(session, intern_b, batch_b["id"])

    create_my_team(session, intern_a, name="Team in A", batch_id=batch_a["id"])
    create_my_team(session, intern_b, name="Team in B", batch_id=batch_b["id"])

    teams_seen_by_a = list_teams(session, intern_a)
    team_names = {t["name"] for t in teams_seen_by_a}
    assert "Team in A" in team_names
    assert "Team in B" in team_names


def test_cross_batch_join_respects_team_change_disabled(session):
    admin = User(name="Admin", corpus_username="admin", role="admin")
    session.add(admin)
    session.flush()

    batch_a = create_batch(session, admin, name="Batch A", start_date="2026-01-01", end_date="2026-12-31")
    batch_b = create_batch(session, admin, name="Batch B", start_date="2026-01-01", end_date="2026-12-31")
    set_team_change_enabled(session, admin, batch_a["id"], enabled=True)
    set_team_change_enabled(session, admin, batch_b["id"], enabled=False)

    intern_a = sync_user_from_corpus(session, {"username": "alice", "full_name": "Alice"})
    set_self_batch(session, intern_a, batch_a["id"])
    intern_b = sync_user_from_corpus(session, {"username": "bob", "full_name": "Bob"})
    set_self_batch(session, intern_b, batch_b["id"])

    team = create_my_team(session, intern_a, name="Restricted Team", batch_id=batch_a["id"])
    create_team(session, admin, name="Admin Team", batch_id=batch_b["id"])

    with pytest.raises(ForbiddenError, match="Team changes are currently disabled"):
        join_team(session, intern_b, team["id"])


def test_intern_can_log_activity_point_entry(session):
    intern = sync_user_from_corpus(session, {"username": "activity-user", "full_name": "Activity User"})
    entry = create_activity_point_entry(
        session,
        intern,
        {
            "activity_key": ACTIVITY_KEYS[0],
            "duration_hours": 42.5,
            "evidence_description": "Project report uploaded.",
        },
    )

    assert entry["user_id"] == intern.id
    assert entry["activity_key"] == ACTIVITY_KEYS[0]
    assert entry["duration_hours"] == 42.5
    assert entry["status"] == "draft"
    assert entry["attribute_ids"] == []


def test_admin_can_evaluate_activity_point_entry(session):
    admin = User(name="Admin", corpus_username="admin-evaluator", role="admin")
    session.add(admin)
    session.flush()

    intern = sync_user_from_corpus(session, {"username": "activity-intern", "full_name": "Intern Evaluator"})
    entry = create_activity_point_entry(
        session,
        intern,
        {
            "activity_key": ACTIVITY_KEYS[1],
            "duration_hours": 35.0,
            "evidence_description": "Attendance sheet and report.",
        },
    )

    evaluated = evaluate_activity_point_entry(
        session,
        admin,
        entry["id"],
        {"status": "evaluated", "points_awarded": 20},
    )

    assert evaluated["status"] == "evaluated"
    assert evaluated["points_awarded"] == 20
    assert evaluated["evaluated_by"] == admin.id
    assert evaluated["evaluated_at"] is not None


def test_nba_attributes_are_seeded_by_default(session):
    attributes = get_nba_attributes(session)

    assert len(attributes) == 12
    assert {attribute["code"] for attribute in attributes} == {f"GA{i}" for i in range(1, 13)}


def test_nba_attributes_can_be_tagged_and_reported(session):
    admin = User(name="Admin", corpus_username="admin-report", role="admin")
    session.add(admin)
    session.flush()

    batch = create_batch(session, admin, name="Batch A", start_date="2026-01-01", end_date="2026-12-31")
    intern = sync_user_from_corpus(session, {"username": "attribute-user", "full_name": "Attribute User"})
    set_self_batch(session, intern, batch["id"])

    attributes = get_nba_attributes(session)
    assert len(attributes) == 12
    assert [attribute["code"] for attribute in attributes[:2]] == ["GA1", "GA10"]

    entry = create_activity_point_entry(
        session,
        intern,
        {
            "activity_key": ACTIVITY_KEYS[2],
            "duration_hours": 40.0,
            "evidence_description": "Report and photographs.",
        },
    )

    tagged = assign_nba_attributes(session, intern, entry["id"], [attributes[0]["id"], attributes[1]["id"]])
    assert set(tagged["attribute_ids"]) == {attributes[0]["id"], attributes[1]["id"]}

    user_report = get_activity_coverage_for_user(session, admin, intern.id)
    assert user_report["total_entries"] == 1
    assert user_report["total_points_awarded"] == 0
    assert len(user_report["coverage"]) == 2

    batch_report = get_activity_coverage_for_batch(session, admin, batch["id"])
    assert batch_report["total_entries"] == 1
    assert batch_report["total_points_awarded"] == 0
    assert len(batch_report["coverage"]) == 2
