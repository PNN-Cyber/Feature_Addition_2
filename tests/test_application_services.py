import os

import pytest
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

from internship_activity_tracker.application.auth_service import sync_user_from_corpus
from internship_activity_tracker.application.batch_service import create_batch, set_team_change_enabled
from internship_activity_tracker.application.branch_service import (
    create_branch,
    delete_branch,
    list_branches,
    update_branch,
)
from internship_activity_tracker.application.degree_service import (
    create_degree,
    delete_degree,
    list_degrees,
    update_degree,
)
from internship_activity_tracker.application.exceptions import ConflictError, ForbiddenError, NotFoundError
from internship_activity_tracker.application.team_service import (
    create_my_team,
    create_team,
    get_team_detail,
    join_team,
    leave_team,
    list_teams,
)
from internship_activity_tracker.application.user_service import set_self_batch, update_self_profile
from internship_activity_tracker.infrastructure.database import Base
from internship_activity_tracker.infrastructure.models import Branch, Degree, Institution, TeamMembership, User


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


def test_corpus_sync_caches_institution(session):
    user = sync_user_from_corpus(
        session,
        {
            "username": "alice",
            "full_name": "Alice",
            "institution_id": "inst-1",
            "institution_name": "Swecha College",
            "_institution": {
                "id": "inst-1",
                "university_name": "Swecha University",
                "college_name": "Swecha College",
                "academic_stream": "Engineering",
                "district": "Hyderabad",
                "address": "Road 1",
                "code": "SC1",
                "college_type": "Degree",
                "management_type": "Private",
                "medium": "English",
            },
        },
    )

    institution = session.get(Institution, "inst-1")
    assert institution is not None
    assert institution.college_name == "Swecha College"
    assert institution.university_name == "Swecha University"
    assert user.institution == institution


def test_corpus_sync_uses_institution_placeholder_when_details_unavailable(session):
    user = sync_user_from_corpus(
        session,
        {
            "username": "alice",
            "full_name": "Alice",
            "institution_id": "inst-1",
            "institution_name": "Swecha College",
        },
    )

    institution = session.get(Institution, "inst-1")
    assert institution is not None
    assert institution.college_name == "Swecha College"
    assert user.institution_id == "inst-1"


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


def test_admin_can_manage_degrees(session):
    admin = User(name="Admin", corpus_username="admin", role="admin")
    session.add(admin)
    session.flush()

    degree = create_degree(session, admin, name="B.Tech", level="UG")
    updated = update_degree(session, admin, degree["id"], name="B.Tech", level="Undergrad", active=False)

    assert updated["level"] == "Undergrad"
    assert updated["active"] is False
    assert list_degrees(session)[0]["name"] == "B.Tech"

    delete_degree(session, admin, degree["id"])
    assert session.get(Degree, degree["id"]) is None


def test_degree_delete_rejects_assigned_users(session):
    admin = User(name="Admin", corpus_username="admin", role="admin")
    session.add(admin)
    session.flush()
    degree = create_degree(session, admin, name="B.Sc", level="UG")
    user = sync_user_from_corpus(session, {"username": "alice", "full_name": "Alice"})
    update_self_profile(session, user, {"degree_id": degree["id"]})

    with pytest.raises(ConflictError, match="Degree cannot be deleted"):
        delete_degree(session, admin, degree["id"])


def test_profile_update_stores_degree(session):
    admin = User(name="Admin", corpus_username="admin", role="admin")
    session.add(admin)
    session.flush()
    degree = create_degree(session, admin, name="BBA", level="UG")
    user = sync_user_from_corpus(session, {"username": "alice", "full_name": "Alice"})

    result = update_self_profile(session, user, {"degree_id": degree["id"]})

    assert result["degree_id"] == degree["id"]
    assert result["degree_name"] == "BBA"


def test_profile_update_rejects_unknown_degree(session):
    user = sync_user_from_corpus(session, {"username": "alice", "full_name": "Alice"})

    with pytest.raises(NotFoundError, match="Degree not found"):
        update_self_profile(session, user, {"degree_id": 999})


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


def test_admin_can_manage_branches(session):
    admin = User(name="Admin", corpus_username="admin", role="admin")
    session.add(admin)
    session.flush()

    degree = create_degree(session, admin, name="B.Tech", level="UG")
    branch = create_branch(session, admin, degree_id=degree["id"], name="Computer Science Engineering")
    assert branch["name"] == "Computer Science Engineering"
    assert branch["degree_id"] == degree["id"]

    # Test update
    updated = update_branch(session, admin, branch["id"], name="CSE", active=False)
    assert updated["name"] == "CSE"
    assert updated["active"] is False

    # Test list
    branches = list_branches(session, degree_id=degree["id"])
    assert len(branches) == 1
    assert branches[0]["name"] == "CSE"

    # Test delete
    delete_branch(session, admin, branch["id"])
    assert session.get(Branch, branch["id"]) is None


def test_degree_delete_cascades_branches(session):
    admin = User(name="Admin", corpus_username="admin", role="admin")
    session.add(admin)
    session.flush()

    degree = create_degree(session, admin, name="B.Tech", level="UG")
    branch = create_branch(session, admin, degree_id=degree["id"], name="CSE")

    # Delete the degree
    delete_degree(session, admin, degree["id"])

    # Branch should be deleted by cascade
    assert session.get(Branch, branch["id"]) is None


def test_profile_update_validates_branch_degree(session):
    admin = User(name="Admin", corpus_username="admin", role="admin")
    session.add(admin)
    session.flush()

    degree_a = create_degree(session, admin, name="B.Tech", level="UG")
    degree_b = create_degree(session, admin, name="BBA", level="UG")

    branch_a = create_branch(session, admin, degree_id=degree_a["id"], name="CSE")
    branch_b = create_branch(session, admin, degree_id=degree_b["id"], name="Finance")

    user = sync_user_from_corpus(session, {"username": "alice", "full_name": "Alice"})

    # Setting degree first
    update_self_profile(session, user, {"degree_id": degree_a["id"]})

    # Setting matching branch should work
    res = update_self_profile(session, user, {"branch_id": branch_a["id"]})
    assert res["branch_id"] == branch_a["id"]
    assert res["branch_name"] == "CSE"

    # Setting mismatched branch should raise ConflictError
    with pytest.raises(ConflictError, match="Selected branch does not belong"):
        update_self_profile(session, user, {"branch_id": branch_b["id"]})
