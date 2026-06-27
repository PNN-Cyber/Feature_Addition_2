"""Integration tests for mentor group service.

These tests require a running PostgreSQL instance (DATABASE_URL).
They are skipped automatically when the DB is unreachable (see conftest.py).
"""

from __future__ import annotations

import os

import pytest
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

from internship_activity_tracker.application.batch_service import create_batch
from internship_activity_tracker.application.exceptions import ConflictError, ForbiddenError, NotFoundError
from internship_activity_tracker.application.mentor_group_service import (
    admin_list_all_groups,
    create_group,
    delete_group,
    get_group,
    list_groups,
    update_group,
)
from internship_activity_tracker.infrastructure.database import Base
from internship_activity_tracker.infrastructure.models import MentorBatch, User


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


# ── helpers ──


def _make_user(session, name, role, **kw):
    u = User(name=name, corpus_username=name.lower(), role=role, **kw)
    session.add(u)
    session.flush()
    return u


def _make_batch(session, admin, name):
    return create_batch(session, admin, name=name, start_date=None, end_date=None)


def _give_batch_access(session, mentor, batch_id):
    session.add(MentorBatch(mentor_id=mentor.id, batch_id=batch_id))
    session.flush()


# ── create_group ──


class TestCreateGroup:
    def test_mentor_creates_group(self, session):
        admin = _make_user(session, "Admin", "admin")
        batch = _make_batch(session, admin, "Summer 2025")
        mentor = _make_user(session, "Mentor", "mentor", batch_id=batch["id"])
        _give_batch_access(session, mentor, batch["id"])
        intern = _make_user(session, "Intern", "intern", batch_id=batch["id"])
        session.flush()

        result = create_group(session, mentor, "My Group", batch["id"], [intern.id])
        assert result["name"] == "My Group"
        assert result["mentor_id"] == mentor.id
        assert intern.id in result["intern_ids"]

    def test_duplicate_name_raises(self, session):
        admin = _make_user(session, "Admin", "admin")
        batch = _make_batch(session, admin, "Summer 2025")
        mentor = _make_user(session, "Mentor", "mentor", batch_id=batch["id"])
        _give_batch_access(session, mentor, batch["id"])
        intern = _make_user(session, "Intern", "intern", batch_id=batch["id"])
        session.flush()
        create_group(session, mentor, "My Group", batch["id"], [intern.id])
        with pytest.raises(ConflictError, match="already have a group named"):
            create_group(session, mentor, "My Group", batch["id"], [intern.id])

    def test_same_name_different_mentor_is_ok(self, session):
        admin = _make_user(session, "Admin", "admin")
        batch = _make_batch(session, admin, "Summer 2025")
        m1 = _make_user(session, "M1", "mentor", batch_id=batch["id"])
        m2 = _make_user(session, "M2", "mentor", batch_id=batch["id"])
        _give_batch_access(session, m1, batch["id"])
        _give_batch_access(session, m2, batch["id"])
        intern = _make_user(session, "Intern", "intern", batch_id=batch["id"])
        session.flush()
        g1 = create_group(session, m1, "Squad", batch["id"], [intern.id])
        g2 = create_group(session, m2, "Squad", batch["id"], [intern.id])
        assert g1["id"] != g2["id"]

    def test_intern_from_wrong_batch_raises(self, session):
        admin = _make_user(session, "Admin", "admin")
        b1 = _make_batch(session, admin, "Batch A")
        b2 = _make_batch(session, admin, "Batch B")
        mentor = _make_user(session, "Mentor", "mentor", batch_id=b1["id"])
        _give_batch_access(session, mentor, b1["id"])
        intern = _make_user(session, "Intern", "intern", batch_id=b2["id"])
        session.flush()
        with pytest.raises(ConflictError, match="does not belong to this batch"):
            create_group(session, mentor, "G", b1["id"], [intern.id])

    def test_admin_creates_for_other_mentor(self, session):
        admin = _make_user(session, "Admin", "admin")
        batch = _make_batch(session, admin, "Summer 2025")
        mentor = _make_user(session, "Mentor", "mentor", batch_id=batch["id"])
        _give_batch_access(session, mentor, batch["id"])
        intern = _make_user(session, "Intern", "intern", batch_id=batch["id"])
        session.flush()

        result = create_group(session, admin, "M's Group", batch["id"], [intern.id], mentor_id=mentor.id)
        assert result["mentor_id"] == mentor.id

    def test_admin_creates_for_mentor_without_batch_access_raises(self, session):
        admin = _make_user(session, "Admin", "admin")
        batch = _make_batch(session, admin, "Summer 2025")
        other = _make_batch(session, admin, "Other Batch")
        mentor = _make_user(session, "Mentor", "mentor", batch_id=batch["id"])
        _give_batch_access(session, mentor, batch["id"])  # only batch access, not other
        intern = _make_user(session, "Intern", "intern", batch_id=other["id"])
        session.flush()
        with pytest.raises(ForbiddenError, match="Target user does not have access"):
            create_group(session, admin, "G", other["id"], [intern.id], mentor_id=mentor.id)

    def test_mentor_cannot_create_for_another_mentor(self, session):
        admin = _make_user(session, "Admin", "admin")
        batch = _make_batch(session, admin, "Summer 2025")
        m1 = _make_user(session, "M1", "mentor", batch_id=batch["id"])
        m2 = _make_user(session, "M2", "mentor", batch_id=batch["id"])
        _give_batch_access(session, m1, batch["id"])
        _give_batch_access(session, m2, batch["id"])
        intern = _make_user(session, "Intern", "intern", batch_id=batch["id"])
        session.flush()
        with pytest.raises(ForbiddenError, match="Only admins can create groups on behalf"):
            create_group(session, m1, "G", batch["id"], [intern.id], mentor_id=m2.id)

    def test_empty_name_raises(self, session):
        admin = _make_user(session, "Admin", "admin")
        batch = _make_batch(session, admin, "Summer 2025")
        mentor = _make_user(session, "Mentor", "mentor", batch_id=batch["id"])
        _give_batch_access(session, mentor, batch["id"])
        session.flush()
        with pytest.raises(ConflictError, match="cannot be empty"):
            create_group(session, mentor, "  ", batch["id"], [1])

    def test_no_interns_raises(self, session):
        admin = _make_user(session, "Admin", "admin")
        batch = _make_batch(session, admin, "Summer 2025")
        mentor = _make_user(session, "Mentor", "mentor", batch_id=batch["id"])
        _give_batch_access(session, mentor, batch["id"])
        session.flush()
        with pytest.raises(ConflictError, match="at least one intern"):
            create_group(session, mentor, "G", batch["id"], [])

    def test_intern_cannot_create(self, session):
        admin = _make_user(session, "Admin", "admin")
        batch = _make_batch(session, admin, "Summer 2025")
        intern = _make_user(session, "Intern", "intern", batch_id=batch["id"])
        session.flush()
        with pytest.raises(ForbiddenError, match="Only mentors and admins"):
            create_group(session, intern, "G", batch["id"], [1])

    def test_mentor_without_batch_access_raises(self, session):
        admin = _make_user(session, "Admin", "admin")
        batch = _make_batch(session, admin, "Summer 2025")
        mentor = _make_user(session, "Mentor", "mentor", batch_id=None)
        # deliberately NOT adding MentorBatch row
        session.flush()
        with pytest.raises(ForbiddenError, match="You do not have access to this batch"):
            create_group(session, mentor, "G", batch["id"], [1])

    def test_nonexistent_target_mentor_raises(self, session):
        admin = _make_user(session, "Admin", "admin")
        batch = _make_batch(session, admin, "Summer 2025")
        intern = _make_user(session, "Intern", "intern", batch_id=batch["id"])
        session.flush()
        with pytest.raises(NotFoundError, match="User 99999 not found"):
            create_group(session, admin, "G", batch["id"], [intern.id], mentor_id=99999)


# ── list_groups / admin_list_all_groups ──


class TestListGroups:
    def test_mentor_sees_only_own_groups(self, session):
        admin = _make_user(session, "Admin", "admin")
        batch = _make_batch(session, admin, "Summer 2025")
        m1 = _make_user(session, "M1", "mentor", batch_id=batch["id"])
        m2 = _make_user(session, "M2", "mentor", batch_id=batch["id"])
        _give_batch_access(session, m1, batch["id"])
        _give_batch_access(session, m2, batch["id"])
        intern = _make_user(session, "Intern", "intern", batch_id=batch["id"])
        session.flush()
        create_group(session, m1, "A", batch["id"], [intern.id])
        create_group(session, m2, "B", batch["id"], [intern.id])
        assert len(list_groups(session, m1)) == 1
        assert list_groups(session, m1)[0]["name"] == "A"

    def test_admin_sees_all_groups(self, session):
        admin = _make_user(session, "Admin", "admin")
        batch = _make_batch(session, admin, "Summer 2025")
        mentor = _make_user(session, "Mentor", "mentor", batch_id=batch["id"])
        _give_batch_access(session, mentor, batch["id"])
        intern = _make_user(session, "Intern", "intern", batch_id=batch["id"])
        session.flush()
        create_group(session, mentor, "G", batch["id"], [intern.id])
        all_groups = admin_list_all_groups(session, admin)
        assert len(all_groups) == 1

    def test_list_filtered_by_batch(self, session):
        admin = _make_user(session, "Admin", "admin")
        batch1 = _make_batch(session, admin, "B1")
        batch2 = _make_batch(session, admin, "B2")
        mentor = _make_user(session, "Mentor", "mentor")
        _give_batch_access(session, mentor, batch1["id"])
        _give_batch_access(session, mentor, batch2["id"])
        intern = _make_user(session, "Intern", "intern", batch_id=batch1["id"])
        intern2 = _make_user(session, "Intern2", "intern", batch_id=batch2["id"])
        session.flush()
        create_group(session, mentor, "G1", batch1["id"], [intern.id])
        create_group(session, mentor, "G2", batch2["id"], [intern2.id])
        groups = list_groups(session, mentor, batch_id=batch1["id"])
        assert len(groups) == 1
        assert groups[0]["name"] == "G1"

    def test_intern_cannot_list(self, session):
        admin = _make_user(session, "Admin", "admin")
        batch = _make_batch(session, admin, "Summer 2025")
        intern = _make_user(session, "Intern", "intern", batch_id=batch["id"])
        session.flush()
        with pytest.raises(ForbiddenError, match="Only mentors and admins"):
            list_groups(session, intern)


# ── get_group ──


class TestGetGroup:
    def test_owner_can_get(self, session):
        admin = _make_user(session, "Admin", "admin")
        batch = _make_batch(session, admin, "Summer 2025")
        mentor = _make_user(session, "Mentor", "mentor", batch_id=batch["id"])
        _give_batch_access(session, mentor, batch["id"])
        intern = _make_user(session, "Intern", "intern", batch_id=batch["id"])
        session.flush()
        group = create_group(session, mentor, "G", batch["id"], [intern.id])
        result = get_group(session, mentor, group["id"])
        assert result["id"] == group["id"]

    def test_other_mentor_cannot_get(self, session):
        admin = _make_user(session, "Admin", "admin")
        batch = _make_batch(session, admin, "Summer 2025")
        m1 = _make_user(session, "M1", "mentor", batch_id=batch["id"])
        m2 = _make_user(session, "M2", "mentor", batch_id=batch["id"])
        _give_batch_access(session, m1, batch["id"])
        _give_batch_access(session, m2, batch["id"])
        intern = _make_user(session, "Intern", "intern", batch_id=batch["id"])
        session.flush()
        group = create_group(session, m1, "G", batch["id"], [intern.id])
        with pytest.raises(ForbiddenError, match="You do not have access"):
            get_group(session, m2, group["id"])

    def test_admin_can_get_any(self, session):
        admin = _make_user(session, "Admin", "admin")
        batch = _make_batch(session, admin, "Summer 2025")
        mentor = _make_user(session, "Mentor", "mentor", batch_id=batch["id"])
        _give_batch_access(session, mentor, batch["id"])
        intern = _make_user(session, "Intern", "intern", batch_id=batch["id"])
        session.flush()
        group = create_group(session, mentor, "G", batch["id"], [intern.id])
        result = get_group(session, admin, group["id"])
        assert result["id"] == group["id"]

    def test_nonexistent_raises(self, session):
        admin = _make_user(session, "Admin", "admin")
        batch = _make_batch(session, admin, "Summer 2025")
        mentor = _make_user(session, "Mentor", "mentor", batch_id=batch["id"])
        _give_batch_access(session, mentor, batch["id"])
        session.flush()
        with pytest.raises(NotFoundError, match="Mentor group not found"):
            get_group(session, admin, 99999)


# ── update_group ──


class TestUpdateGroup:
    def test_rename(self, session):
        admin = _make_user(session, "Admin", "admin")
        batch = _make_batch(session, admin, "Summer 2025")
        mentor = _make_user(session, "Mentor", "mentor", batch_id=batch["id"])
        _give_batch_access(session, mentor, batch["id"])
        intern = _make_user(session, "Intern", "intern", batch_id=batch["id"])
        session.flush()
        group = create_group(session, mentor, "Old", batch["id"], [intern.id])
        updated = update_group(session, mentor, group["id"], name="New")
        assert updated["name"] == "New"

    def test_replace_members(self, session):
        admin = _make_user(session, "Admin", "admin")
        batch = _make_batch(session, admin, "Summer 2025")
        mentor = _make_user(session, "Mentor", "mentor", batch_id=batch["id"])
        _give_batch_access(session, mentor, batch["id"])
        i1 = _make_user(session, "I1", "intern", batch_id=batch["id"])
        i2 = _make_user(session, "I2", "intern", batch_id=batch["id"])
        session.flush()
        group = create_group(session, mentor, "G", batch["id"], [i1.id])
        updated = update_group(session, mentor, group["id"], intern_ids=[i2.id])
        assert updated["intern_ids"] == [i2.id]

    def test_rename_to_existing_name_raises(self, session):
        admin = _make_user(session, "Admin", "admin")
        batch = _make_batch(session, admin, "Summer 2025")
        mentor = _make_user(session, "Mentor", "mentor", batch_id=batch["id"])
        _give_batch_access(session, mentor, batch["id"])
        i1 = _make_user(session, "I1", "intern", batch_id=batch["id"])
        i2 = _make_user(session, "I2", "intern", batch_id=batch["id"])
        session.flush()
        create_group(session, mentor, "Existing", batch["id"], [i1.id])
        g2 = create_group(session, mentor, "Other", batch["id"], [i2.id])
        with pytest.raises(ConflictError, match="already have a group named"):
            update_group(session, mentor, g2["id"], name="Existing")

    def test_other_mentor_cannot_update(self, session):
        admin = _make_user(session, "Admin", "admin")
        batch = _make_batch(session, admin, "Summer 2025")
        m1 = _make_user(session, "M1", "mentor", batch_id=batch["id"])
        m2 = _make_user(session, "M2", "mentor", batch_id=batch["id"])
        _give_batch_access(session, m1, batch["id"])
        _give_batch_access(session, m2, batch["id"])
        intern = _make_user(session, "Intern", "intern", batch_id=batch["id"])
        session.flush()
        group = create_group(session, m1, "G", batch["id"], [intern.id])
        with pytest.raises(ForbiddenError, match="permission"):
            update_group(session, m2, group["id"], name="X")

    def test_empty_intern_ids_raises(self, session):
        admin = _make_user(session, "Admin", "admin")
        batch = _make_batch(session, admin, "Summer 2025")
        mentor = _make_user(session, "Mentor", "mentor", batch_id=batch["id"])
        _give_batch_access(session, mentor, batch["id"])
        intern = _make_user(session, "Intern", "intern", batch_id=batch["id"])
        session.flush()
        group = create_group(session, mentor, "G", batch["id"], [intern.id])
        with pytest.raises(ConflictError, match="at least one intern"):
            update_group(session, mentor, group["id"], intern_ids=[])


# ── delete_group ──


class TestDeleteGroup:
    def test_owner_deletes(self, session):
        admin = _make_user(session, "Admin", "admin")
        batch = _make_batch(session, admin, "Summer 2025")
        mentor = _make_user(session, "Mentor", "mentor", batch_id=batch["id"])
        _give_batch_access(session, mentor, batch["id"])
        intern = _make_user(session, "Intern", "intern", batch_id=batch["id"])
        session.flush()
        group = create_group(session, mentor, "G", batch["id"], [intern.id])
        delete_group(session, mentor, group["id"])
        with pytest.raises(NotFoundError):
            get_group(session, admin, group["id"])

    def test_admin_deletes(self, session):
        admin = _make_user(session, "Admin", "admin")
        batch = _make_batch(session, admin, "Summer 2025")
        mentor = _make_user(session, "Mentor", "mentor", batch_id=batch["id"])
        _give_batch_access(session, mentor, batch["id"])
        intern = _make_user(session, "Intern", "intern", batch_id=batch["id"])
        session.flush()
        group = create_group(session, mentor, "G", batch["id"], [intern.id])
        delete_group(session, admin, group["id"])
        with pytest.raises(NotFoundError):
            get_group(session, admin, group["id"])

    def test_other_mentor_cannot_delete(self, session):
        admin = _make_user(session, "Admin", "admin")
        batch = _make_batch(session, admin, "Summer 2025")
        m1 = _make_user(session, "M1", "mentor", batch_id=batch["id"])
        m2 = _make_user(session, "M2", "mentor", batch_id=batch["id"])
        _give_batch_access(session, m1, batch["id"])
        _give_batch_access(session, m2, batch["id"])
        intern = _make_user(session, "Intern", "intern", batch_id=batch["id"])
        session.flush()
        group = create_group(session, m1, "G", batch["id"], [intern.id])
        with pytest.raises(ForbiddenError, match="permission"):
            delete_group(session, m2, group["id"])


# ── remove_intern_from_all_groups_in_batch ──


class TestRemoveInternFromGroups:
    def test_intern_removed_when_moved_to_other_batch(self, session):
        from internship_activity_tracker.application.user_service import update_user_profile

        admin = _make_user(session, "Admin", "admin")
        batch_a = _make_batch(session, admin, "Batch A")
        batch_b = _make_batch(session, admin, "Batch B")
        mentor = _make_user(session, "Mentor", "mentor", batch_id=batch_a["id"])
        _give_batch_access(session, mentor, batch_a["id"])
        intern = _make_user(session, "Intern", "intern", batch_id=batch_a["id"])
        intern2 = _make_user(session, "Intern2", "intern", batch_id=batch_a["id"])
        session.flush()
        group = create_group(session, mentor, "G", batch_a["id"], [intern.id, intern2.id])
        assert intern.id in group["intern_ids"]

        # Move intern to batch_b
        update_user_profile(session, admin, intern.id, {"batch_id": batch_b["id"]})
        session.flush()

        # Re-fetch group — moved intern should be gone, remaining intern preserved
        updated = get_group(session, admin, group["id"])
        assert intern.id not in updated["intern_ids"]
        assert intern2.id in updated["intern_ids"]

    def test_group_auto_deleted_when_last_intern_removed(self, session):
        from internship_activity_tracker.application.user_service import update_user_profile

        admin = _make_user(session, "Admin", "admin")
        batch_a = _make_batch(session, admin, "Batch A")
        batch_b = _make_batch(session, admin, "Batch B")
        mentor = _make_user(session, "Mentor", "mentor", batch_id=batch_a["id"])
        _give_batch_access(session, mentor, batch_a["id"])
        intern = _make_user(session, "OnlyIntern", "intern", batch_id=batch_a["id"])
        session.flush()
        group = create_group(session, mentor, "G", batch_a["id"], [intern.id])

        # Move the only intern out
        update_user_profile(session, admin, intern.id, {"batch_id": batch_b["id"]})
        session.flush()

        # Group should be auto-deleted
        with pytest.raises(NotFoundError):
            get_group(session, admin, group["id"])
