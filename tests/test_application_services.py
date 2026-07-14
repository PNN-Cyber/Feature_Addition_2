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
from internship_activity_tracker.infrastructure.database import Base
from internship_activity_tracker.infrastructure.models import TeamMembership, User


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


def test_faculty_role_and_assignment_logic(session):
    from internship_activity_tracker.application.batch_service import list_batches
    from internship_activity_tracker.application.exceptions import ConflictError, ForbiddenError
    from internship_activity_tracker.application.team_service import list_teams
    from internship_activity_tracker.application.user_service import (
        create_user,
        get_user,
        list_users,
        update_user_profile,
    )
    from internship_activity_tracker.infrastructure.models import User

    admin = User(name="Admin", corpus_username="admin", role="admin")
    session.add(admin)
    session.flush()

    # 1. Create a faculty user
    faculty1 = create_user(session, admin, {"name": "Dr. Smith", "corpus_username": "smith", "role": "faculty"})
    assert faculty1["role"] == "faculty"

    # 2. Create another non-faculty user
    mentor1 = create_user(session, admin, {"name": "Mentor Mark", "corpus_username": "mark", "role": "mentor"})

    # 3. Create an intern and try to assign mentor1 as faculty (should fail)
    with pytest.raises(
        ConflictError, match="Referenced faculty user does not exist or does not have the 'faculty' role."
    ):
        create_user(
            session,
            admin,
            {"name": "Intern One", "corpus_username": "intern1", "role": "intern", "faculty_id": mentor1["id"]},
        )

    # 4. Create an intern and assign faculty1
    intern1 = create_user(
        session,
        admin,
        {"name": "Intern One", "corpus_username": "intern1", "role": "intern", "faculty_id": faculty1["id"]},
    )
    assert intern1["faculty_id"] == faculty1["id"]
    assert intern1["faculty_name"] == "Dr. Smith"

    # 5. Create another intern without assigned faculty
    intern2 = create_user(session, admin, {"name": "Intern Two", "corpus_username": "intern2", "role": "intern"})

    # 6. Test list_users for faculty1
    faculty_user_obj = session.get(User, faculty1["id"])
    users_seen_by_faculty = list_users(session, faculty_user_obj)
    assert len(users_seen_by_faculty) == 1
    assert users_seen_by_faculty[0]["id"] == intern1["id"]

    # 7. Test get_user access controls for faculty1
    # Should be allowed to see intern1
    assert get_user(session, faculty_user_obj, intern1["id"])["id"] == intern1["id"]
    # Should be allowed to see self
    assert get_user(session, faculty_user_obj, faculty1["id"])["id"] == faculty1["id"]
    # Should NOT be allowed to see intern2
    with pytest.raises(ForbiddenError, match="You do not have access to this user."):
        get_user(session, faculty_user_obj, intern2["id"])

    # 8. Reassign faculty using update_user_profile
    faculty2 = create_user(session, admin, {"name": "Prof. Jones", "corpus_username": "jones", "role": "faculty"})
    updated_intern1 = update_user_profile(session, admin, intern1["id"], {"faculty_id": faculty2["id"]})
    assert updated_intern1["faculty_id"] == faculty2["id"]
    assert updated_intern1["faculty_name"] == "Prof. Jones"

    # 9. Test list_batches and list_teams filtering for faculty
    batch1 = create_batch(session, admin, name="Batch 1", start_date="2026-01-01", end_date="2026-12-31")
    batch2 = create_batch(session, admin, name="Batch 2", start_date="2026-01-01", end_date="2026-12-31")

    # Assign intern1 to batch1
    update_user_profile(session, admin, intern1["id"], {"batch_id": batch1["id"]})

    # Create teams
    team1 = create_team(session, admin, name="Team 1", batch_id=batch1["id"])
    _ = create_team(session, admin, name="Team 2", batch_id=batch2["id"])

    faculty2_obj = session.get(User, faculty2["id"])

    # faculty2 has intern1 in batch1. Should see only batch1 in list_batches.
    batches = list_batches(session, faculty2_obj)
    assert len(batches) == 1
    assert batches[0]["id"] == batch1["id"]

    # faculty2 should see only team1 in list_teams.
    teams = list_teams(session, faculty2_obj)
    assert len(teams) == 1
    assert teams[0]["id"] == team1["id"]
