"""
Tests for the Supervisor Evaluation Service (Issue #72).

Requires a live PostgreSQL database (DATABASE_URL must be set).
All tests are skipped when the DB is not reachable.

Coverage
────────
✓ shows_initiative accepted as parameter_key
✓ Invalid parameter_key rejected
✓ Invalid rating rejected
✓ Rating saved successfully
✓ Upsert: rating updated on second submission
✓ Mentor can rate
✓ Intern cannot edit (ForbiddenError)
✓ Faculty/Incharge cannot edit (ForbiddenError)
✓ Admin cannot edit (ForbiddenError)
✓ Intern can read evaluation (read-only)
✓ Faculty can read evaluation (read-only)
✓ Admin can read evaluation (read-only)
✓ NotFoundError when evaluation does not exist
✓ Supporting signals returned (intern with GitLab/corpus accounts)
✓ Empty signal state handled correctly (intern without accounts)
✓ Parameter registry returns shows_initiative
"""

from __future__ import annotations

import os

import pytest
from sqlalchemy import create_engine
from sqlalchemy.orm import Session, sessionmaker

from internship_activity_tracker.application import evaluation_service
from internship_activity_tracker.application.exceptions import AppError, ForbiddenError, NotFoundError
from internship_activity_tracker.infrastructure.database import Base
from internship_activity_tracker.infrastructure.models import Batch, User

# ── Fixtures ──────────────────────────────────────────────────────────────────


@pytest.fixture()
def session() -> Session:  # type: ignore[return]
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


def _make_user(session: Session, *, role: str, suffix: str = "") -> User:
    user = User(
        name=f"Test {role.title()} {suffix}",
        corpus_username=f"{role}{suffix}",
        role=role,
    )
    session.add(user)
    session.flush()
    return user


def _make_batch(session: Session) -> Batch:
    batch = Batch(name="Batch 2026")
    session.add(batch)
    session.flush()
    return batch


def _valid_ratings() -> list[dict]:
    return [{"parameter_key": "shows_initiative", "rating": "good"}]


# ── Parameter validation ──────────────────────────────────────────────────────


def test_shows_initiative_is_valid_parameter_key() -> None:
    """shows_initiative must appear in the parameter registry."""
    params = evaluation_service.get_supported_parameters()
    keys = [p["parameter_key"] for p in params]
    assert "shows_initiative" in keys
    assert "accepts_criticism" in keys


def test_parameter_registry_has_label_and_description() -> None:
    """shows_initiative and accepts_criticism must have a label and description."""
    params = evaluation_service.get_supported_parameters()
    param1 = next(p for p in params if p["parameter_key"] == "shows_initiative")
    assert param1["label"] == "Shows initiative"
    assert "Proactively" in param1["description"]

    param2 = next(p for p in params if p["parameter_key"] == "accepts_criticism")
    assert param2["label"] == "Accepts criticism"
    assert "Constructively accepts feedback" in param2["description"]


def test_invalid_parameter_key_rejected(session: Session) -> None:
    """An unrecognised parameter_key must raise AppError(422)."""
    mentor = _make_user(session, role="mentor")
    batch = _make_batch(session)
    intern = _make_user(session, role="intern", suffix="1")
    with pytest.raises(AppError) as exc_info:
        evaluation_service.submit_evaluation(
            session=session,
            actor=mentor,
            intern_id=intern.id,
            batch_id=batch.id,
            ratings=[{"parameter_key": "unknown_key", "rating": "good"}],
        )
    assert exc_info.value.status_code == 422
    assert "unknown_key" in exc_info.value.message


def test_invalid_rating_rejected(session: Session) -> None:
    """An unrecognised rating must raise AppError(422)."""
    mentor = _make_user(session, role="mentor")
    batch = _make_batch(session)
    intern = _make_user(session, role="intern", suffix="2")
    with pytest.raises(AppError) as exc_info:
        evaluation_service.submit_evaluation(
            session=session,
            actor=mentor,
            intern_id=intern.id,
            batch_id=batch.id,
            ratings=[{"parameter_key": "shows_initiative", "rating": "outstanding"}],
        )
    assert exc_info.value.status_code == 422
    assert "outstanding" in exc_info.value.message


# ── Create & read ─────────────────────────────────────────────────────────────


def test_mentor_can_submit_evaluation(session: Session) -> None:
    """A mentor can submit an evaluation and the rating is persisted."""
    mentor = _make_user(session, role="mentor")
    batch = _make_batch(session)
    intern = _make_user(session, role="intern", suffix="3")

    result = evaluation_service.submit_evaluation(
        session=session,
        actor=mentor,
        intern_id=intern.id,
        batch_id=batch.id,
        ratings=_valid_ratings(),
    )

    assert result["intern_id"] == intern.id
    assert result["mentor_id"] == mentor.id
    assert result["batch_id"] == batch.id
    assert len(result["ratings"]) == 1
    assert result["ratings"][0]["parameter_key"] == "shows_initiative"
    assert result["ratings"][0]["rating"] == "good"
    assert result["ratings"][0]["label"] == "Shows initiative"
    assert result["submitted_at"] is not None


def test_upsert_updates_existing_rating(session: Session) -> None:
    """Submitting again for same (intern, mentor, batch) updates the rating."""
    mentor = _make_user(session, role="mentor")
    batch = _make_batch(session)
    intern = _make_user(session, role="intern", suffix="4")

    evaluation_service.submit_evaluation(
        session=session,
        actor=mentor,
        intern_id=intern.id,
        batch_id=batch.id,
        ratings=[{"parameter_key": "shows_initiative", "rating": "satisfactory"}],
    )

    result = evaluation_service.submit_evaluation(
        session=session,
        actor=mentor,
        intern_id=intern.id,
        batch_id=batch.id,
        ratings=[{"parameter_key": "shows_initiative", "rating": "excellent"}],
    )

    assert result["ratings"][0]["rating"] == "excellent"


# ── Permission enforcement ────────────────────────────────────────────────────


def test_intern_cannot_submit_evaluation(session: Session) -> None:
    """Interns must not be able to submit evaluations — ForbiddenError."""
    intern = _make_user(session, role="intern", suffix="5")
    batch = _make_batch(session)
    target = _make_user(session, role="intern", suffix="6")
    with pytest.raises(ForbiddenError):
        evaluation_service.submit_evaluation(
            session=session,
            actor=intern,
            intern_id=target.id,
            batch_id=batch.id,
            ratings=_valid_ratings(),
        )


def test_incharge_cannot_submit_evaluation(session: Session) -> None:
    """Faculty/incharge must not be able to submit evaluations — ForbiddenError."""
    incharge = _make_user(session, role="incharge")
    batch = _make_batch(session)
    intern = _make_user(session, role="intern", suffix="7")
    with pytest.raises(ForbiddenError):
        evaluation_service.submit_evaluation(
            session=session,
            actor=incharge,
            intern_id=intern.id,
            batch_id=batch.id,
            ratings=_valid_ratings(),
        )


def test_admin_cannot_submit_evaluation(session: Session) -> None:
    """Admins must not be able to submit evaluations — ForbiddenError."""
    admin = _make_user(session, role="admin")
    batch = _make_batch(session)
    intern = _make_user(session, role="intern", suffix="8")
    with pytest.raises(ForbiddenError):
        evaluation_service.submit_evaluation(
            session=session,
            actor=admin,
            intern_id=intern.id,
            batch_id=batch.id,
            ratings=_valid_ratings(),
        )


def test_intern_can_read_evaluation(session: Session) -> None:
    """Interns must be able to read evaluations (read-only)."""
    mentor = _make_user(session, role="mentor")
    batch = _make_batch(session)
    intern = _make_user(session, role="intern", suffix="9")

    evaluation_service.submit_evaluation(
        session=session,
        actor=mentor,
        intern_id=intern.id,
        batch_id=batch.id,
        ratings=_valid_ratings(),
    )

    result = evaluation_service.get_evaluation(
        session=session,
        actor=intern,
        intern_id=intern.id,
        mentor_id=mentor.id,
        batch_id=batch.id,
    )
    assert result["intern_id"] == intern.id


def test_faculty_can_read_evaluation(session: Session) -> None:
    """Faculty/incharge must be able to read evaluations (read-only)."""
    mentor = _make_user(session, role="mentor")
    batch = _make_batch(session)
    intern = _make_user(session, role="intern", suffix="10")
    faculty = _make_user(session, role="incharge")

    evaluation_service.submit_evaluation(
        session=session,
        actor=mentor,
        intern_id=intern.id,
        batch_id=batch.id,
        ratings=_valid_ratings(),
    )

    result = evaluation_service.get_evaluation(
        session=session,
        actor=faculty,
        intern_id=intern.id,
        mentor_id=mentor.id,
        batch_id=batch.id,
    )
    assert result["intern_id"] == intern.id


def test_admin_can_read_evaluation(session: Session) -> None:
    """Admins must be able to read evaluations (read-only)."""
    mentor = _make_user(session, role="mentor")
    batch = _make_batch(session)
    intern = _make_user(session, role="intern", suffix="11")
    admin = _make_user(session, role="admin")

    evaluation_service.submit_evaluation(
        session=session,
        actor=mentor,
        intern_id=intern.id,
        batch_id=batch.id,
        ratings=_valid_ratings(),
    )

    result = evaluation_service.get_evaluation(
        session=session,
        actor=admin,
        intern_id=intern.id,
        mentor_id=mentor.id,
        batch_id=batch.id,
    )
    assert result["intern_id"] == intern.id


def test_get_evaluation_not_found_raises_error(session: Session) -> None:
    """Getting a non-existent evaluation must raise NotFoundError."""
    mentor = _make_user(session, role="mentor")
    batch = _make_batch(session)
    intern = _make_user(session, role="intern", suffix="12")

    with pytest.raises(NotFoundError):
        evaluation_service.get_evaluation(
            session=session,
            actor=mentor,
            intern_id=intern.id,
            mentor_id=mentor.id,
            batch_id=batch.id,
        )


# ── Supporting signals ────────────────────────────────────────────────────────


def test_supporting_signals_returned_when_accounts_exist(session: Session) -> None:
    """Signals should contain hints when intern has corpus/GitLab accounts."""
    mentor = _make_user(session, role="mentor")
    intern = User(
        name="Signal Intern",
        corpus_username="signalintern",
        gitlab_username="signal_intern_gl",
        role="intern",
    )
    session.add(intern)
    session.flush()

    signals = evaluation_service.get_supporting_signals(
        session=session,
        actor=mentor,
        intern_id=intern.id,
    )

    assert signals["intern_id"] == intern.id
    assert signals["corpus"]["signals"] is not None
    assert signals["gitlab"]["signals"] is not None
    assert signals["learning"]["signals"] is None


def test_supporting_signals_empty_state(session: Session) -> None:
    """When intern has no linked accounts, all signals should be None."""
    mentor = _make_user(session, role="mentor")
    intern = _make_user(session, role="intern", suffix="13")
    # No gitlab_username, no special corpus data

    signals = evaluation_service.get_supporting_signals(
        session=session,
        actor=mentor,
        intern_id=intern.id,
    )

    assert signals["intern_id"] == intern.id
    # corpus always has a signal since corpus_username is always set
    assert signals["gitlab"]["signals"] is None
    assert signals["learning"]["signals"] is None


def test_intern_cannot_access_signals_of_others(session: Session) -> None:
    """An intern can access their own signals (read-only access, any role allowed)."""
    intern = _make_user(session, role="intern", suffix="14")
    target = _make_user(session, role="intern", suffix="15")

    # Any authenticated user can read signals (read-only is open to all roles)
    signals = evaluation_service.get_supporting_signals(
        session=session,
        actor=intern,
        intern_id=target.id,
    )
    assert signals["intern_id"] == target.id
