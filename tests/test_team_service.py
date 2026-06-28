import os

import pytest
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

from internship_activity_tracker.application.auth_service import sync_user_from_corpus
from internship_activity_tracker.application.batch_service import create_batch, set_team_change_enabled
from internship_activity_tracker.application.exceptions import ConflictError, ForbiddenError, NotFoundError
from internship_activity_tracker.application.team_service import (
    create_my_team,
    create_team,
    delete_team,
    get_my_membership_history,
    get_team,
    get_team_detail,
    join_team,
    leave_team,
    list_team_members,
    list_teams,
    update_team,
)
from internship_activity_tracker.application.user_service import set_self_batch, update_user_profile
from internship_activity_tracker.infrastructure.database import Base
from internship_activity_tracker.infrastructure.models import Team, TeamMembership, User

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


@pytest.fixture()
def admin(session):
    user = User(name="Admin", corpus_username="admin", role="admin")
    session.add(user)
    session.flush()
    return user


def _make_batch(session, admin):
    b = create_batch(session, admin, name="Batch X", start_date="2026-01-01", end_date="2026-12-31")
    set_team_change_enabled(session, admin, b["id"], enabled=True)
    return b


def _make_intern(session, batch):
    user = sync_user_from_corpus(session, {"username": "intern1", "full_name": "Intern One"})
    set_self_batch(session, user, batch["id"])
    return user


def _make_team(session, intern, batch):
    return create_my_team(session, intern, name="Test Team", batch_id=batch["id"])


# ── create_team (admin) ────────────────────────────────────────────────────


class TestCreateTeam:
    def test_admin_creates_team(self, session, admin):
        batch = _make_batch(session, admin)
        result = create_team(session, admin, name="Admin Team", batch_id=batch["id"])
        assert result["name"] == "Admin Team"
        assert result["batch_id"] == batch["id"]
        assert result["created_by"] == admin.id
        assert result["is_active"] is True
        assert result["member_count"] == 0

    def test_non_admin_raises(self, session, admin):
        batch = _make_batch(session, admin)
        intern = _make_intern(session, batch)
        with pytest.raises(ForbiddenError):
            create_team(session, intern, name="Should Fail", batch_id=batch["id"])

    def test_duplicate_name_raises(self, session, admin):
        batch = _make_batch(session, admin)
        create_team(session, admin, name="Unique Name", batch_id=batch["id"])
        with pytest.raises(ConflictError, match="already exists"):
            create_team(session, admin, name="Unique Name", batch_id=batch["id"])

    def test_batch_not_found_raises(self, session, admin):
        with pytest.raises(NotFoundError, match="Batch not found"):
            create_team(session, admin, name="Orphan Team", batch_id=9999)


# ── create_my_team (intern) ────────────────────────────────────────────────


class TestCreateMyTeam:
    def test_intern_creates_and_joins(self, session, admin):
        batch = _make_batch(session, admin)
        intern = _make_intern(session, batch)
        result = create_my_team(session, intern, name="My Team", batch_id=batch["id"])
        assert result["name"] == "My Team"
        assert result["batch_id"] == batch["id"]
        assert result["member_count"] == 1
        assert session.get(User, intern.id).team_id == result["id"]

    def test_cannot_create_in_other_batch(self, session, admin):
        batch = _make_batch(session, admin)
        intern = _make_intern(session, batch)
        other = create_batch(session, admin, name="Other Batch", start_date="2026-01-01", end_date="2026-12-31")
        with pytest.raises(ForbiddenError, match="own batch"):
            create_my_team(session, intern, name="Wrong Batch", batch_id=other["id"])

    def test_mentor_cannot_use(self, session, admin):
        batch = _make_batch(session, admin)
        mentor = User(name="Mentor", corpus_username="mentor", role="mentor", batch_id=batch["id"])
        session.add(mentor)
        session.flush()
        with pytest.raises(ForbiddenError):
            create_my_team(session, mentor, name="Mentor Team", batch_id=batch["id"])

    def test_admin_cannot_use(self, session, admin):
        batch = _make_batch(session, admin)
        with pytest.raises(ForbiddenError):
            create_my_team(session, admin, name="Admin Team", batch_id=batch["id"])

    def test_duplicate_name_raises(self, session, admin):
        batch = _make_batch(session, admin)
        intern = _make_intern(session, batch)
        create_my_team(session, intern, name="Dup Name", batch_id=batch["id"])
        with pytest.raises(ConflictError, match="already exists"):
            create_my_team(session, intern, name="Dup Name", batch_id=batch["id"])

    def test_team_change_disabled_raises(self, session, admin):
        batch = _make_batch(session, admin)
        set_team_change_enabled(session, admin, batch["id"], enabled=False)
        other_intern = sync_user_from_corpus(session, {"username": "intern2", "full_name": "Intern Two"})
        set_self_batch(session, other_intern, batch["id"])
        with pytest.raises(ForbiddenError, match="disabled"):
            create_my_team(session, other_intern, name="Blocked Team", batch_id=batch["id"])

    def test_no_batch_raises(self, session):
        intern_no_batch = sync_user_from_corpus(session, {"username": "nobatch", "full_name": "No Batch"})
        with pytest.raises(ForbiddenError, match="own batch"):
            create_my_team(session, intern_no_batch, name="Homeless", batch_id=1)


# ── join_team ──────────────────────────────────────────────────────────────


class TestJoinTeam:
    def test_intern_joins_same_batch(self, session, admin):
        batch = _make_batch(session, admin)
        intern = _make_intern(session, batch)
        team = _make_team(session, intern, batch)
        result = join_team(session, intern, team["id"])
        assert result["id"] == intern.id
        assert session.get(User, intern.id).team_id == team["id"]

    def test_intern_joins_other_batch_keeps_batch(self, session, admin):
        batch = _make_batch(session, admin)
        batch_b = create_batch(session, admin, name="Batch B", start_date="2026-01-01", end_date="2026-12-31")
        set_team_change_enabled(session, admin, batch_b["id"], enabled=True)
        intern_a = sync_user_from_corpus(session, {"username": "alice", "full_name": "Alice"})
        set_self_batch(session, intern_a, batch["id"])
        intern_b = sync_user_from_corpus(session, {"username": "bob", "full_name": "Bob"})
        set_self_batch(session, intern_b, batch_b["id"])
        t = create_my_team(session, intern_a, name="Cross Team", batch_id=batch["id"])
        join_team(session, intern_b, t["id"])
        assert session.get(User, intern_b.id).batch_id == batch_b["id"]

    def test_intern_cannot_join_another_user(self, session, admin):
        batch = _make_batch(session, admin)
        intern = _make_intern(session, batch)
        team = _make_team(session, intern, batch)
        other = sync_user_from_corpus(session, {"username": "other", "full_name": "Other"})
        with pytest.raises(ForbiddenError, match="own team membership"):
            join_team(session, intern, team["id"], target_user=other)

    def test_mentor_cannot_join(self, session, admin):
        batch = _make_batch(session, admin)
        intern = _make_intern(session, batch)
        team = _make_team(session, intern, batch)
        mentor = User(name="Mentor", corpus_username="mentor", role="mentor")
        session.add(mentor)
        session.flush()
        with pytest.raises(ForbiddenError, match="Mentors cannot"):
            join_team(session, mentor, team["id"])

    def test_team_change_disabled_blocks_join(self, session, admin):
        batch = _make_batch(session, admin)
        set_team_change_enabled(session, admin, batch["id"], enabled=False)
        other = sync_user_from_corpus(session, {"username": "blocked", "full_name": "Blocked"})
        set_self_batch(session, other, batch["id"])
        t = create_team(session, admin, name="Orphan Team", batch_id=batch["id"])
        with pytest.raises(ForbiddenError, match="disabled"):
            join_team(session, other, t["id"])

    def test_team_not_found_raises(self, session, admin):
        batch = _make_batch(session, admin)
        intern = _make_intern(session, batch)
        with pytest.raises(NotFoundError, match="Team not found"):
            join_team(session, intern, 9999)

    def test_admin_joins_other_user(self, session, admin):
        batch = _make_batch(session, admin)
        intern = _make_intern(session, batch)
        team = _make_team(session, intern, batch)
        result = join_team(session, admin, team["id"], target_user=intern)
        assert result["id"] == intern.id
        assert session.get(User, intern.id).team_id == team["id"]

    def test_moving_teams_closes_old_membership(self, session, admin):
        batch = _make_batch(session, admin)
        intern = _make_intern(session, batch)
        create_my_team(session, intern, name="First Team", batch_id=batch["id"])
        t2 = create_team(session, admin, name="Second Team", batch_id=batch["id"])
        join_team(session, intern, t2["id"])
        assert session.get(User, intern.id).team_id == t2["id"]
        memberships = (
            session.query(TeamMembership)
            .filter(TeamMembership.user_id == intern.id)
            .order_by(TeamMembership.joined_at)
            .all()
        )
        assert len(memberships) == 2
        assert memberships[0].left_at is not None
        assert memberships[1].left_at is None


# ── leave_team ─────────────────────────────────────────────────────────────


class TestLeaveTeam:
    def test_intern_leaves_team(self, session, admin):
        batch = _make_batch(session, admin)
        intern = _make_intern(session, batch)
        team = _make_team(session, intern, batch)
        leave_team(session, intern, team["id"])
        assert session.get(User, intern.id).team_id is None

    def test_not_member_raises(self, session, admin):
        batch = _make_batch(session, admin)
        intern = _make_intern(session, batch)
        t = create_team(session, admin, name="Empty Team", batch_id=batch["id"])
        with pytest.raises(ConflictError, match="not a member"):
            leave_team(session, intern, t["id"])

    def test_intern_cannot_leave_another_user(self, session, admin):
        batch = _make_batch(session, admin)
        intern = _make_intern(session, batch)
        team = _make_team(session, intern, batch)
        other = sync_user_from_corpus(session, {"username": "other", "full_name": "Other"})
        with pytest.raises(ForbiddenError, match="own team membership"):
            leave_team(session, intern, team["id"], target_user=other)

    def test_mentor_cannot_leave(self, session, admin):
        batch = _make_batch(session, admin)
        intern = _make_intern(session, batch)
        team = _make_team(session, intern, batch)
        mentor = User(name="Mentor", corpus_username="mentor", role="mentor")
        session.add(mentor)
        session.flush()
        with pytest.raises(ForbiddenError, match="Mentors cannot"):
            leave_team(session, mentor, team["id"])

    def test_admin_leaves_other_user(self, session, admin):
        batch = _make_batch(session, admin)
        intern = _make_intern(session, batch)
        team = _make_team(session, intern, batch)
        join_team(session, admin, team["id"], target_user=intern)
        leave_team(session, admin, team["id"], target_user=intern)
        assert session.get(User, intern.id).team_id is None

    def test_team_closes_when_last_member_leaves(self, session, admin):
        batch = _make_batch(session, admin)
        intern = _make_intern(session, batch)
        t = create_my_team(session, intern, name="Temp Team", batch_id=batch["id"])
        leave_team(session, intern, t["id"])
        team_obj = session.get(Team, t["id"])
        assert team_obj.end_date is not None

    def test_team_stays_open_when_others_remain(self, session, admin):
        batch = _make_batch(session, admin)
        intern = _make_intern(session, batch)
        other = sync_user_from_corpus(session, {"username": "other2", "full_name": "Other2"})
        set_self_batch(session, other, batch["id"])
        t = create_my_team(session, intern, name="Shared Team", batch_id=batch["id"])
        join_team(session, other, t["id"])
        leave_team(session, intern, t["id"])
        team_obj = session.get(Team, t["id"])
        assert team_obj.end_date is None


# ── list_teams ─────────────────────────────────────────────────────────────


class TestListTeams:
    def test_intern_sees_all_teams(self, session, admin):
        batch = _make_batch(session, admin)
        intern = _make_intern(session, batch)
        create_team(session, admin, name="Admin Team", batch_id=batch["id"])
        other_batch = create_batch(session, admin, name="Other Batch", start_date="2026-01-01", end_date="2026-12-31")
        set_team_change_enabled(session, admin, other_batch["id"], enabled=True)
        other_intern = sync_user_from_corpus(session, {"username": "other", "full_name": "Other"})
        set_self_batch(session, other_intern, other_batch["id"])
        create_my_team(session, other_intern, name="Other Batch Team", batch_id=other_batch["id"])
        teams = list_teams(session, intern)
        names = {t["name"] for t in teams}
        assert "Admin Team" in names
        assert "Other Batch Team" in names

    def test_intern_without_batch_sees_nothing(self, session, admin):
        batch = _make_batch(session, admin)
        create_team(session, admin, name="Some Team", batch_id=batch["id"])
        no_batch = sync_user_from_corpus(session, {"username": "nobatch", "full_name": "No Batch"})
        teams = list_teams(session, no_batch)
        assert teams == []

    def test_admin_sees_all(self, session, admin):
        batch = _make_batch(session, admin)
        create_team(session, admin, name="Team A", batch_id=batch["id"])
        other = create_batch(session, admin, name="Other", start_date="2026-01-01", end_date="2026-12-31")
        create_team(session, admin, name="Team B", batch_id=other["id"])
        assert len(list_teams(session, admin)) >= 2

    def test_active_only_filters(self, session, admin):
        batch = _make_batch(session, admin)
        intern = _make_intern(session, batch)
        t = create_my_team(session, intern, name="Active Team", batch_id=batch["id"])
        leave_team(session, intern, t["id"])
        create_team(session, admin, name="Still Active", batch_id=batch["id"])
        active = list_teams(session, admin, active_only=True)
        names = {t["name"] for t in active}
        assert "Active Team" not in names
        assert "Still Active" in names

    def test_filter_by_batch_ids(self, session, admin):
        batch = _make_batch(session, admin)
        other = create_batch(session, admin, name="Other", start_date="2026-01-01", end_date="2026-12-31")
        create_team(session, admin, name="Team X", batch_id=batch["id"])
        create_team(session, admin, name="Team Y", batch_id=other["id"])
        filtered = list_teams(session, admin, batch_ids=[other["id"]])
        assert len(filtered) == 1
        assert filtered[0]["name"] == "Team Y"


# ── get_team ───────────────────────────────────────────────────────────────


class TestGetTeam:
    def test_intern_can_view_any_team(self, session, admin):
        batch = _make_batch(session, admin)
        intern = _make_intern(session, batch)
        t = create_team(session, admin, name="Viewable Team", batch_id=batch["id"])
        result = get_team(session, intern, t["id"])
        assert result["name"] == "Viewable Team"

    def test_admin_can_view(self, session, admin):
        batch = _make_batch(session, admin)
        intern = _make_intern(session, batch)
        t = create_my_team(session, intern, name="Secret Team", batch_id=batch["id"])
        result = get_team(session, admin, t["id"])
        assert result["name"] == "Secret Team"

    def test_not_found_raises(self, session, admin):
        batch = _make_batch(session, admin)
        intern = _make_intern(session, batch)
        with pytest.raises(NotFoundError, match="Team not found"):
            get_team(session, intern, 9999)

    def test_returns_expected_fields(self, session, admin):
        batch = _make_batch(session, admin)
        intern = _make_intern(session, batch)
        team = _make_team(session, intern, batch)
        result = get_team(session, intern, team["id"])
        assert "id" in result
        assert "name" in result
        assert "batch_id" in result
        assert "is_active" in result
        assert result["is_active"] is True


# ── get_team_detail ────────────────────────────────────────────────────────


class TestGetTeamDetail:
    def test_returns_members_and_history(self, session, admin):
        batch = _make_batch(session, admin)
        intern = _make_intern(session, batch)
        team = _make_team(session, intern, batch)
        other = sync_user_from_corpus(session, {"username": "second", "full_name": "Second"})
        set_self_batch(session, other, batch["id"])
        join_team(session, other, team["id"])
        detail = get_team_detail(session, admin, team["id"])
        usernames = {u["corpus_username"] for u in detail["users"]}
        assert "intern1" in usernames
        assert "second" in usernames
        assert len(detail["history"]) == 2

    def test_intern_can_view_detail(self, session, admin):
        batch = _make_batch(session, admin)
        intern = _make_intern(session, batch)
        other = sync_user_from_corpus(session, {"username": "second", "full_name": "Second"})
        set_self_batch(session, other, batch["id"])
        t = create_my_team(session, intern, name="Detail Team", batch_id=batch["id"])
        detail = get_team_detail(session, other, t["id"])
        assert detail["name"] == "Detail Team"


# ── list_team_members ──────────────────────────────────────────────────────


class TestListTeamMembers:
    def test_intern_can_list_members_of_any_team(self, session, admin):
        batch = _make_batch(session, admin)
        intern = _make_intern(session, batch)
        other = sync_user_from_corpus(session, {"username": "second", "full_name": "Second"})
        set_self_batch(session, other, batch["id"])
        t = create_my_team(session, intern, name="Member Team", batch_id=batch["id"])
        join_team(session, other, t["id"])
        members = list_team_members(session, other, t["id"])
        assert len(members) == 2

    def test_admin_can_list(self, session, admin):
        batch = _make_batch(session, admin)
        intern = _make_intern(session, batch)
        team = _make_team(session, intern, batch)
        members = list_team_members(session, admin, team["id"])
        assert len(members) == 1


# ── update_team ────────────────────────────────────────────────────────────


class TestUpdateTeam:
    def test_admin_renames_team(self, session, admin):
        batch = _make_batch(session, admin)
        intern = _make_intern(session, batch)
        team = _make_team(session, intern, batch)
        result = update_team(session, admin, team["id"], name="Renamed Team")
        assert result["name"] == "Renamed Team"

    def test_non_admin_raises(self, session, admin):
        batch = _make_batch(session, admin)
        intern = _make_intern(session, batch)
        team = _make_team(session, intern, batch)
        with pytest.raises(ForbiddenError):
            update_team(session, intern, team["id"], name="Should Fail")

    def test_duplicate_name_raises(self, session, admin):
        batch = _make_batch(session, admin)
        intern = _make_intern(session, batch)
        team = _make_team(session, intern, batch)
        create_team(session, admin, name="Existing Team", batch_id=batch["id"])
        with pytest.raises(ConflictError, match="already exists"):
            update_team(session, admin, team["id"], name="Existing Team")

    def test_team_not_found_raises(self, session, admin):
        with pytest.raises(NotFoundError):
            update_team(session, admin, 9999, name="Ghost")

    def test_same_name_is_noop(self, session, admin):
        batch = _make_batch(session, admin)
        intern = _make_intern(session, batch)
        team = _make_team(session, intern, batch)
        result = update_team(session, admin, team["id"], name="Test Team")
        assert result["name"] == "Test Team"


# ── delete_team ────────────────────────────────────────────────────────────


class TestDeleteTeam:
    def test_admin_deletes_empty_team(self, session, admin):
        batch = _make_batch(session, admin)
        t = create_team(session, admin, name="Empty Team", batch_id=batch["id"])
        delete_team(session, admin, t["id"])
        with pytest.raises(NotFoundError):
            get_team(session, admin, t["id"])

    def test_delete_with_members_raises(self, session, admin):
        batch = _make_batch(session, admin)
        intern = _make_intern(session, batch)
        team = _make_team(session, intern, batch)
        with pytest.raises(ConflictError, match="Remove all team members"):
            delete_team(session, admin, team["id"])

    def test_non_admin_raises(self, session, admin):
        batch = _make_batch(session, admin)
        intern = _make_intern(session, batch)
        team = _make_team(session, intern, batch)
        with pytest.raises(ForbiddenError):
            delete_team(session, intern, team["id"])

    def test_not_found_raises(self, session, admin):
        with pytest.raises(NotFoundError):
            delete_team(session, admin, 9999)


# ── get_my_membership_history ──────────────────────────────────────────────


class TestGetMyMembershipHistory:
    def test_returns_all_past_teams(self, session, admin):
        batch = _make_batch(session, admin)
        intern = _make_intern(session, batch)
        create_my_team(session, intern, name="First Team", batch_id=batch["id"])
        t2 = create_team(session, admin, name="Second Team", batch_id=batch["id"])
        join_team(session, intern, t2["id"])
        leave_team(session, intern, t2["id"])
        history = get_my_membership_history(session, intern)
        assert len(history) == 3
        assert history[0]["team_name"] == "Second Team"
        assert history[2]["team_name"] == "First Team"

    def test_empty_when_no_history(self, session, admin):
        batch = _make_batch(session, admin)
        intern = _make_intern(session, batch)
        history = get_my_membership_history(session, intern)
        assert history == []


# ── Cross-batch scenarios ──────────────────────────────────────────────────


class TestCrossBatch:
    def test_intern_joins_cross_batch_keeps_batch(self, session, admin):
        batch = _make_batch(session, admin)
        batch_b = create_batch(session, admin, name="Batch B", start_date="2026-01-01", end_date="2026-12-31")
        set_team_change_enabled(session, admin, batch_b["id"], enabled=True)
        intern_a = sync_user_from_corpus(session, {"username": "alice", "full_name": "Alice"})
        set_self_batch(session, intern_a, batch["id"])
        intern_b = sync_user_from_corpus(session, {"username": "bob", "full_name": "Bob"})
        set_self_batch(session, intern_b, batch_b["id"])
        t = create_my_team(session, intern_a, name="Cross Team", batch_id=batch["id"])
        join_team(session, intern_b, t["id"])
        assert session.get(User, intern_b.id).batch_id == batch_b["id"]

    def test_team_has_members_from_multiple_batches(self, session, admin):
        batch = _make_batch(session, admin)
        batch_b = create_batch(session, admin, name="Batch B", start_date="2026-01-01", end_date="2026-12-31")
        set_team_change_enabled(session, admin, batch_b["id"], enabled=True)
        intern_a = sync_user_from_corpus(session, {"username": "alice", "full_name": "Alice"})
        set_self_batch(session, intern_a, batch["id"])
        intern_b = sync_user_from_corpus(session, {"username": "bob", "full_name": "Bob"})
        set_self_batch(session, intern_b, batch_b["id"])
        t = create_my_team(session, intern_a, name="Mixed Team", batch_id=batch["id"])
        join_team(session, intern_b, t["id"])
        detail = get_team_detail(session, intern_a, t["id"])
        assert {u["corpus_username"] for u in detail["users"]} == {"alice", "bob"}

    def test_intern_sees_cross_batch_teams_in_list(self, session, admin):
        batch = _make_batch(session, admin)
        batch_b = create_batch(session, admin, name="Batch B", start_date="2026-01-01", end_date="2026-12-31")
        set_team_change_enabled(session, admin, batch_b["id"], enabled=True)
        intern_a = sync_user_from_corpus(session, {"username": "alice", "full_name": "Alice"})
        set_self_batch(session, intern_a, batch["id"])
        intern_b = sync_user_from_corpus(session, {"username": "bob", "full_name": "Bob"})
        set_self_batch(session, intern_b, batch_b["id"])
        create_my_team(session, intern_a, name="Team A", batch_id=batch["id"])
        create_my_team(session, intern_b, name="Team B", batch_id=batch_b["id"])
        teams = list_teams(session, intern_a)
        assert {t["name"] for t in teams} == {"Team A", "Team B"}

    def test_cross_batch_join_blocked_when_disabled(self, session, admin):
        batch = _make_batch(session, admin)
        batch_b = create_batch(session, admin, name="Batch B", start_date="2026-01-01", end_date="2026-12-31")
        set_team_change_enabled(session, admin, batch_b["id"], enabled=False)
        intern_a = sync_user_from_corpus(session, {"username": "alice", "full_name": "Alice"})
        set_self_batch(session, intern_a, batch["id"])
        intern_b = sync_user_from_corpus(session, {"username": "bob", "full_name": "Bob"})
        set_self_batch(session, intern_b, batch_b["id"])
        t = create_my_team(session, intern_a, name="Restricted", batch_id=batch["id"])
        with pytest.raises(ForbiddenError, match="disabled"):
            join_team(session, intern_b, t["id"])

    def test_batch_change_preserves_team_membership(self, session, admin):
        batch = _make_batch(session, admin)
        intern = _make_intern(session, batch)
        t = create_my_team(session, intern, name="My Team", batch_id=batch["id"])
        other = create_batch(session, admin, name="Other Batch", start_date="2026-01-01", end_date="2026-12-31")
        update_user_profile(session, admin, intern.id, {"batch_id": other["id"]})
        assert session.get(User, intern.id).team_id == t["id"]

    def test_team_reopens_when_new_member_joins_closed_team(self, session, admin):
        batch = _make_batch(session, admin)
        intern = _make_intern(session, batch)
        t = create_my_team(session, intern, name="Reopenable", batch_id=batch["id"])
        leave_team(session, intern, t["id"])
        team_obj = session.get(Team, t["id"])
        assert team_obj.end_date is not None
        other = sync_user_from_corpus(session, {"username": "new", "full_name": "New Member"})
        set_self_batch(session, other, batch["id"])
        join_team(session, other, t["id"])
        team_obj = session.get(Team, t["id"])
        assert team_obj.end_date is None
