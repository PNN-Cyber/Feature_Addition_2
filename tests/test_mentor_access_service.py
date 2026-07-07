import os

import pytest
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

from internship_activity_tracker.application import departmental_coordinator_service, mentor_access_service
from internship_activity_tracker.application.access import (
    can_access_batch,
    departmental_coordinator_batch_ids,
    mentor_batch_ids,
    mentor_visible_batch_ids,
)
from internship_activity_tracker.application.batch_service import list_batches
from internship_activity_tracker.application.exceptions import ConflictError, ForbiddenError, NotFoundError
from internship_activity_tracker.infrastructure.database import Base
from internship_activity_tracker.infrastructure.models import Batch, DepartmentalCoordinator, User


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


# ── Helpers ────────────────────────────────────────────────────────────────────


def _make_admin(session, username: str = "admin") -> User:
    u = User(name="Admin", corpus_username=username, role="admin")
    session.add(u)
    session.flush()
    return u


def _make_mentor(session, username: str = "mentor1") -> User:
    u = User(name="Mentor", corpus_username=username, role="mentor")
    session.add(u)
    session.flush()
    return u


def _make_intern(session, username: str = "intern1") -> User:
    u = User(name="Intern", corpus_username=username, role="intern")
    session.add(u)
    session.flush()
    return u


def _make_batch(session, name: str = "Batch A") -> Batch:
    b = Batch(name=name)
    session.add(b)
    session.flush()
    return b


# ── list_assignments ───────────────────────────────────────────────────────────


def test_list_assignments_empty(session):
    admin = _make_admin(session)
    assert mentor_access_service.list_assignments(session, admin) == []


def test_list_assignments_forbidden_for_mentor(session):
    mentor = _make_mentor(session)
    with pytest.raises(ForbiddenError):
        mentor_access_service.list_assignments(session, mentor)


def test_list_assignments_forbidden_for_intern(session):
    intern = _make_intern(session)
    with pytest.raises(ForbiddenError):
        mentor_access_service.list_assignments(session, intern)


# ── create_assignment ──────────────────────────────────────────────────────────


def test_create_assignment_single_batch(session):
    admin = _make_admin(session)
    mentor = _make_mentor(session)
    batch = _make_batch(session)

    result = mentor_access_service.create_assignment(session, admin, mentor.id, batch.id)

    assert result["mentor_id"] == mentor.id
    assert result["batch_id"] == batch.id
    assert result["mentor_name"] == mentor.name
    assert result["batch_name"] == batch.name


def test_create_assignment_multiple_batches_same_mentor(session):
    """A mentor can be assigned to more than one batch."""
    admin = _make_admin(session)
    mentor = _make_mentor(session)
    batch_a = _make_batch(session, "Batch A")
    batch_b = _make_batch(session, "Batch B")
    batch_c = _make_batch(session, "Batch C")

    mentor_access_service.create_assignment(session, admin, mentor.id, batch_a.id)
    mentor_access_service.create_assignment(session, admin, mentor.id, batch_b.id)
    mentor_access_service.create_assignment(session, admin, mentor.id, batch_c.id)

    assignments = mentor_access_service.list_assignments(session, admin)
    assigned_batch_ids = {a["batch_id"] for a in assignments if a["mentor_id"] == mentor.id}
    assert assigned_batch_ids == {batch_a.id, batch_b.id, batch_c.id}


def test_create_assignment_multiple_mentors_same_batch(session):
    """Multiple mentors can be assigned to the same batch."""
    admin = _make_admin(session)
    mentor_a = _make_mentor(session, "mentor_a")
    mentor_b = _make_mentor(session, "mentor_b")
    batch = _make_batch(session)

    mentor_access_service.create_assignment(session, admin, mentor_a.id, batch.id)
    mentor_access_service.create_assignment(session, admin, mentor_b.id, batch.id)

    assignments = mentor_access_service.list_assignments(session, admin)
    mentor_ids = {a["mentor_id"] for a in assignments}
    assert {mentor_a.id, mentor_b.id} <= mentor_ids


def test_create_assignment_duplicate_raises_conflict(session):
    admin = _make_admin(session)
    mentor = _make_mentor(session)
    batch = _make_batch(session)

    mentor_access_service.create_assignment(session, admin, mentor.id, batch.id)
    with pytest.raises(ConflictError):
        mentor_access_service.create_assignment(session, admin, mentor.id, batch.id)


def test_create_assignment_missing_mentor_raises_not_found(session):
    admin = _make_admin(session)
    batch = _make_batch(session)
    with pytest.raises(NotFoundError):
        mentor_access_service.create_assignment(session, admin, 99999, batch.id)


def test_create_assignment_missing_batch_raises_not_found(session):
    admin = _make_admin(session)
    mentor = _make_mentor(session)
    with pytest.raises(NotFoundError):
        mentor_access_service.create_assignment(session, admin, mentor.id, 99999)


def test_create_assignment_forbidden_for_non_admin(session):
    mentor = _make_mentor(session)
    batch = _make_batch(session)
    with pytest.raises(ForbiddenError):
        mentor_access_service.create_assignment(session, mentor, mentor.id, batch.id)


# ── delete_assignment ──────────────────────────────────────────────────────────


def test_delete_assignment_removes_row(session):
    admin = _make_admin(session)
    mentor = _make_mentor(session)
    batch = _make_batch(session)

    mentor_access_service.create_assignment(session, admin, mentor.id, batch.id)
    mentor_access_service.delete_assignment(session, admin, mentor.id, batch.id)
    session.flush()

    assignments = mentor_access_service.list_assignments(session, admin)
    assert assignments == []


def test_delete_one_batch_leaves_others(session):
    admin = _make_admin(session)
    mentor = _make_mentor(session)
    batch_a = _make_batch(session, "Batch A")
    batch_b = _make_batch(session, "Batch B")

    mentor_access_service.create_assignment(session, admin, mentor.id, batch_a.id)
    mentor_access_service.create_assignment(session, admin, mentor.id, batch_b.id)
    mentor_access_service.delete_assignment(session, admin, mentor.id, batch_a.id)
    session.flush()

    assignments = mentor_access_service.list_assignments(session, admin)
    remaining_batch_ids = {a["batch_id"] for a in assignments}
    assert batch_b.id in remaining_batch_ids
    assert batch_a.id not in remaining_batch_ids


def test_delete_nonexistent_assignment_raises_not_found(session):
    admin = _make_admin(session)
    mentor = _make_mentor(session)
    batch = _make_batch(session)
    with pytest.raises(NotFoundError):
        mentor_access_service.delete_assignment(session, admin, mentor.id, batch.id)


def test_delete_assignment_forbidden_for_non_admin(session):
    admin = _make_admin(session)
    mentor = _make_mentor(session)
    batch = _make_batch(session)
    mentor_access_service.create_assignment(session, admin, mentor.id, batch.id)
    with pytest.raises(ForbiddenError):
        mentor_access_service.delete_assignment(session, mentor, mentor.id, batch.id)


# ── batch scoping for mentor role ─────────────────────────────────────────────


def test_mentor_batch_ids_returns_assigned_batches(session):
    admin = _make_admin(session)
    mentor = _make_mentor(session)
    batch_a = _make_batch(session, "Batch A")
    batch_b = _make_batch(session, "Batch B")

    mentor_access_service.create_assignment(session, admin, mentor.id, batch_a.id)
    mentor_access_service.create_assignment(session, admin, mentor.id, batch_b.id)
    session.refresh(mentor)

    ids = mentor_batch_ids(session, mentor)
    assert set(ids) == {batch_a.id, batch_b.id}


def test_mentor_batch_ids_empty_before_assignment(session):
    mentor = _make_mentor(session)
    assert mentor_batch_ids(session, mentor) == []


def test_can_access_batch_true_for_assigned_mentor(session):
    admin = _make_admin(session)
    mentor = _make_mentor(session)
    batch = _make_batch(session)

    mentor_access_service.create_assignment(session, admin, mentor.id, batch.id)
    session.refresh(mentor)

    assert can_access_batch(session, mentor, batch.id) is True


def test_can_access_batch_false_for_unassigned_mentor(session):
    mentor = _make_mentor(session)
    batch = _make_batch(session)
    assert can_access_batch(session, mentor, batch.id) is False


def test_can_access_batch_always_true_for_admin(session):
    admin = _make_admin(session)
    batch = _make_batch(session)
    assert can_access_batch(session, admin, batch.id) is True


def test_list_batches_scoped_for_mentor(session):
    """Mentor sees only their assigned batches through list_batches (drives all dropdowns)."""
    admin = _make_admin(session)
    mentor = _make_mentor(session)
    batch_a = _make_batch(session, "Batch A")
    batch_b = _make_batch(session, "Batch B")
    _make_batch(session, "Batch C")  # unassigned

    mentor_access_service.create_assignment(session, admin, mentor.id, batch_a.id)
    mentor_access_service.create_assignment(session, admin, mentor.id, batch_b.id)
    session.refresh(mentor)

    visible = list_batches(session, mentor)
    visible_names = {b["name"] for b in visible}
    assert visible_names == {"Batch A", "Batch B"}
    assert "Batch C" not in visible_names


def test_list_batches_shows_all_for_admin(session):
    admin = _make_admin(session)
    _make_batch(session, "Batch A")
    _make_batch(session, "Batch B")

    visible = list_batches(session, admin)
    assert len(visible) == 2


# ── departmental coordinator designations ────────────────────────────────────


def test_designate_departmental_coordinator_requires_admin(session):
    mentor = _make_mentor(session)
    batch = _make_batch(session)
    with pytest.raises(ForbiddenError):
        departmental_coordinator_service.designate(session, mentor, mentor.id, batch.id)


def test_designate_departmental_coordinator_requires_mentor_user(session):
    admin = _make_admin(session)
    intern = _make_intern(session)
    batch = _make_batch(session)

    with pytest.raises(ConflictError):
        departmental_coordinator_service.designate(session, admin, intern.id, batch.id)


def test_designate_departmental_coordinator_creates_batch_scoped_designation(session):
    admin = _make_admin(session)
    mentor = _make_mentor(session)
    batch = _make_batch(session)

    result = departmental_coordinator_service.designate(session, admin, mentor.id, batch.id)

    assert result["user_id"] == mentor.id
    assert result["batch_id"] == batch.id
    assert result["assigned_by"] == admin.id
    assert result["is_active"] is True
    assert result["revoked_at"] == ""


def test_duplicate_active_departmental_coordinator_raises_conflict(session):
    admin = _make_admin(session)
    mentor = _make_mentor(session)
    batch = _make_batch(session)

    departmental_coordinator_service.designate(session, admin, mentor.id, batch.id)
    with pytest.raises(ConflictError):
        departmental_coordinator_service.designate(session, admin, mentor.id, batch.id)


def test_revoke_departmental_coordinator_preserves_history(session):
    admin = _make_admin(session)
    mentor = _make_mentor(session)
    batch = _make_batch(session)

    departmental_coordinator_service.designate(session, admin, mentor.id, batch.id)
    revoked = departmental_coordinator_service.revoke(session, admin, mentor.id, batch.id)
    session.flush()

    assert revoked["is_active"] is False
    assert revoked["revoked_at"] != ""
    row = session.query(DepartmentalCoordinator).one()
    assert row.user_id == mentor.id
    assert row.batch_id == batch.id
    assert row.revoked_at is not None


def test_departmental_coordinator_batch_visibility_is_active_only(session):
    admin = _make_admin(session)
    mentor = _make_mentor(session)
    assigned_batch = _make_batch(session, "Assigned Batch")
    coordinator_batch = _make_batch(session, "Coordinator Batch")
    other_batch = _make_batch(session, "Other Batch")

    mentor_access_service.create_assignment(session, admin, mentor.id, assigned_batch.id)
    departmental_coordinator_service.designate(session, admin, mentor.id, coordinator_batch.id)
    session.refresh(mentor)

    assert set(mentor_batch_ids(session, mentor)) == {assigned_batch.id}
    assert set(departmental_coordinator_batch_ids(session, mentor)) == {coordinator_batch.id}
    assert set(mentor_visible_batch_ids(session, mentor)) == {assigned_batch.id, coordinator_batch.id}
    assert can_access_batch(session, mentor, coordinator_batch.id) is True
    assert can_access_batch(session, mentor, other_batch.id) is False

    visible_names = {batch["name"] for batch in list_batches(session, mentor)}
    assert visible_names == {"Assigned Batch", "Coordinator Batch"}

    departmental_coordinator_service.revoke(session, admin, mentor.id, coordinator_batch.id)
    session.flush()

    assert departmental_coordinator_batch_ids(session, mentor) == []
    assert can_access_batch(session, mentor, coordinator_batch.id) is False
