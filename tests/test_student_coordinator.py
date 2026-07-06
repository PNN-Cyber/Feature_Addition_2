import os

import pytest
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

from internship_activity_tracker.application.batch_service import create_batch
from internship_activity_tracker.application.exceptions import ConflictError, ForbiddenError, NotFoundError
from internship_activity_tracker.application.student_coordinator_service import (
    designate_student_coordinator,
    list_student_coordinators,
    revoke_student_coordinator,
)
from internship_activity_tracker.infrastructure.database import Base
from internship_activity_tracker.infrastructure.models import User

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
    user = User(name="Admin User", corpus_username="admin", role="admin")
    session.add(user)
    session.flush()
    return user


@pytest.fixture()
def batch(session, admin):
    b = create_batch(session, admin, name="Summer 2026", start_date="2026-06-01", end_date="2026-08-31")
    from internship_activity_tracker.infrastructure.models import Batch

    return session.get(Batch, b["id"])


@pytest.fixture()
def other_batch(session, admin):
    b = create_batch(session, admin, name="Winter 2026", start_date="2026-11-01", end_date="2026-12-31")
    from internship_activity_tracker.infrastructure.models import Batch

    return session.get(Batch, b["id"])


def test_student_coordinator_crud(session, admin, batch, other_batch):
    # Setup Interns
    i1 = User(name="Alice", corpus_username="alice", role="intern", batch_id=batch.id)
    i2 = User(name="Bob", corpus_username="bob", role="intern", batch_id=other_batch.id)
    m1 = User(name="Mentor Charlie", corpus_username="charlie", role="mentor", batch_id=batch.id)
    session.add_all([i1, i2, m1])
    session.flush()

    # 1. Designate intern successfully
    sc1 = designate_student_coordinator(session, admin, batch.id, i1.id)
    assert sc1["user_id"] == i1.id
    assert sc1["batch_id"] == batch.id
    assert sc1["is_active"] is True
    assert sc1["revoked_at"] == ""

    # 2. Designate already active coordinator is rejected
    with pytest.raises(ConflictError):
        designate_student_coordinator(session, admin, batch.id, i1.id)

    # 3. Designate non-intern is rejected
    with pytest.raises(ForbiddenError):
        designate_student_coordinator(session, admin, batch.id, m1.id)

    # 4. Designate intern from another batch is rejected
    with pytest.raises(ForbiddenError):
        designate_student_coordinator(session, admin, batch.id, i2.id)

    # 5. List student coordinators (active only)
    coordinators = list_student_coordinators(session, admin, batch.id, active_only=True)
    assert len(coordinators) == 1
    assert coordinators[0]["user_id"] == i1.id

    # 6. Revoke coordinator
    revoke_student_coordinator(session, admin, batch.id, i1.id)

    # List active only should be empty now
    coordinators_active = list_student_coordinators(session, admin, batch.id, active_only=True)
    assert len(coordinators_active) == 0

    # List all should contain the revoked one
    coordinators_all = list_student_coordinators(session, admin, batch.id, active_only=False)
    assert len(coordinators_all) == 1
    assert coordinators_all[0]["user_id"] == i1.id
    assert coordinators_all[0]["is_active"] is False
    assert coordinators_all[0]["revoked_at"] != ""

    # Attempt to revoke again is rejected
    with pytest.raises(NotFoundError):
        revoke_student_coordinator(session, admin, batch.id, i1.id)

    # 7. Re-designation of the same revoked coordinator reactivates it
    sc1_reactivated = designate_student_coordinator(session, admin, batch.id, i1.id)
    assert sc1_reactivated["user_id"] == i1.id
    assert sc1_reactivated["is_active"] is True
    assert sc1_reactivated["revoked_at"] == ""


def test_student_coordinator_permissions(session, admin, batch):
    i1 = User(name="Alice", corpus_username="alice", role="intern", batch_id=batch.id)
    i2 = User(name="Bob", corpus_username="bob", role="intern", batch_id=batch.id)
    session.add_all([i1, i2])
    session.flush()

    # Intern cannot designate
    with pytest.raises(ForbiddenError):
        designate_student_coordinator(session, i1, batch.id, i2.id)

    # Admin designates successfully
    designate_student_coordinator(session, admin, batch.id, i2.id)

    # Intern in the same batch can list
    lst = list_student_coordinators(session, i1, batch.id)
    assert len(lst) == 1

    # Intern cannot revoke
    with pytest.raises(ForbiddenError):
        revoke_student_coordinator(session, i1, batch.id, i2.id)
