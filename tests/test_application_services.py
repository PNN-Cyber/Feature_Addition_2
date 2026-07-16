import os
import uuid

import pytest
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

from internship_activity_tracker.application.auth_service import sync_user_from_corpus
from internship_activity_tracker.application.batch_service import create_batch, set_team_change_enabled
from internship_activity_tracker.application.exceptions import ForbiddenError, NotFoundError
from internship_activity_tracker.application.team_service import (
    create_my_team,
    create_team,
    get_team_detail,
    join_team,
    leave_team,
    list_teams,
)
from internship_activity_tracker.application.user_service import create_user, set_self_batch, update_user_profile
from internship_activity_tracker.infrastructure.database import Base
from internship_activity_tracker.infrastructure.models import Institution, TeamMembership, User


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


def test_corpus_sync_links_only_imported_institution(session):
    institution = Institution(
        id=uuid.uuid4(),
        university_name="OSMANIA UNIVERSITY",
        college_name="example college",
    )
    session.add(institution)
    session.flush()

    user = sync_user_from_corpus(
        session,
        {
            "username": "linked-user",
            "full_name": "Linked User",
            "institution_id": str(institution.id),
        },
    )

    assert user.institution_id == institution.id
    assert user.institution_name == "example college"


def test_user_institution_is_validated_and_name_is_derived(session):
    admin = User(name="Admin", corpus_username="institution-admin", role="admin")
    institution = Institution(
        id=uuid.uuid4(),
        university_name="OSMANIA UNIVERSITY",
        college_name="example college",
    )
    session.add_all([admin, institution])
    session.flush()

    created = create_user(
        session,
        admin,
        {
            "name": "Intern",
            "corpus_username": "institution-intern",
            "institution_id": institution.id,
        },
    )
    assert created["institution_id"] == str(institution.id)
    assert created["institution_name"] == "example college"

    with pytest.raises(NotFoundError):
        update_user_profile(
            session,
            admin,
            created["id"],
            {"institution_id": uuid.uuid4()},
        )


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
