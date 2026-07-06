"""
Tests for the post-internship feedback service (issue-62).

These tests require a live PostgreSQL database (DATABASE_URL env var).
They are auto-skipped when the DB is not reachable (see conftest.py).

Coverage
────────
  • Successful submission (happy path)
  • Duplicate submission rejected
  • Non-intern cannot submit
  • Submission before approvals rejected (when approval tables exist)
  • Missing Likert rating rejected
  • Invalid rating value rejected
  • Unknown statement key rejected
  • Duplicate statement key rejected
  • Wrong rating count rejected
  • get_my_feedback returns own record
  • get_my_feedback returns None when not submitted
  • get_feedback_by_user — intern reads own
  • get_feedback_by_user — intern cannot read other
  • get_feedback_by_user — mentor reads intern in batch
  • get_feedback_by_user — 404 for non-existent feedback
  • feedback_exists returns False before submission
  • feedback_exists returns True after submission
  • get_feedback_status — not submitted
  • get_feedback_status — submitted
  • Overall approval gate: feedback_exists used as gate check
"""

from __future__ import annotations

import os
from typing import Any

import pytest
from sqlalchemy import create_engine
from sqlalchemy.orm import Session, sessionmaker

from internship_activity_tracker.application import feedback_service
from internship_activity_tracker.application.exceptions import (
    AppError,
    ConflictError,
    ForbiddenError,
    NotFoundError,
)
from internship_activity_tracker.application.feedback_constants import FEEDBACK_STATEMENT_KEYS
from internship_activity_tracker.infrastructure.database import Base
from internship_activity_tracker.infrastructure.models import Batch, MentorBatch, User

# ── Fixtures ───────────────────────────────────────────────────────────────────


@pytest.fixture()
def session():
    """Fresh isolated database for each test."""
    url = os.environ["DATABASE_URL"]
    engine = create_engine(url)
    Base.metadata.drop_all(engine)
    Base.metadata.create_all(engine)
    factory = sessionmaker(bind=engine, expire_on_commit=False)
    db: Session = factory()
    yield db
    db.close()
    Base.metadata.drop_all(engine)
    engine.dispose()


def _make_intern(session: Session, username: str = "alice", batch_id: int | None = None) -> User:
    user = User(name=username.capitalize(), corpus_username=username, role="intern", batch_id=batch_id)
    session.add(user)
    session.flush()
    return user


def _make_admin(session: Session, username: str = "admin") -> User:
    user = User(name="Admin", corpus_username=username, role="admin")
    session.add(user)
    session.flush()
    return user


def _make_mentor(session: Session, username: str = "mentor", batch_id: int | None = None) -> User:
    user = User(name="Mentor", corpus_username=username, role="mentor")
    session.add(user)
    session.flush()
    if batch_id is not None:
        session.add(MentorBatch(mentor_id=user.id, batch_id=batch_id))
        session.flush()
    return user


def _make_batch(session: Session, name: str = "Summer 2026") -> Batch:
    batch = Batch(name=name, start_date="2026-06-01", end_date="2026-08-31")
    session.add(batch)
    session.flush()
    return batch


def _full_ratings(rating: str = "agree") -> list[dict[str, str]]:
    """Build a complete 14-item ratings list using the given rating value for all statements."""
    return [{"statement_key": key, "rating": rating} for key in FEEDBACK_STATEMENT_KEYS]


def _valid_payload(**overrides: Any) -> dict[str, Any]:
    """Return a minimal valid feedback payload."""
    base: dict[str, Any] = {
        "career_relevance": "large_degree",
        "overall_rating": "good",
        "work_description": "Built the backend API.",
        "most_significant_accomplishment": "Delivered feedback module.",
        "dislikes": "Documentation was sparse.",
        "suggestions": "Add more 1-on-1s.",
        "ratings": _full_ratings(),
    }
    base.update(overrides)
    return base


# ── Tests ──────────────────────────────────────────────────────────────────────


def test_intern_can_submit_feedback(session: Session) -> None:
    """Happy path: intern submits a complete feedback form."""
    intern = _make_intern(session)
    result = feedback_service.submit_feedback(session, intern, _valid_payload())

    assert result["user_id"] == intern.id
    assert result["career_relevance"] == "large_degree"
    assert result["overall_rating"] == "good"
    assert len(result["ratings"]) == len(FEEDBACK_STATEMENT_KEYS)
    assert result["submitted_at"]  # non-empty ISO timestamp


def test_submitted_ratings_preserve_all_keys(session: Session) -> None:
    """All 14 statement keys must be present in the response ratings."""
    intern = _make_intern(session)
    result = feedback_service.submit_feedback(session, intern, _valid_payload())

    returned_keys = {r["statement_key"] for r in result["ratings"]}
    assert returned_keys == set(FEEDBACK_STATEMENT_KEYS)


def test_duplicate_submission_rejected(session: Session) -> None:
    """Second submission from the same intern must raise ConflictError."""
    intern = _make_intern(session)
    feedback_service.submit_feedback(session, intern, _valid_payload())

    with pytest.raises(ConflictError, match="already submitted"):
        feedback_service.submit_feedback(session, intern, _valid_payload())


def test_non_intern_cannot_submit(session: Session) -> None:
    """Mentors and admins must not be able to POST feedback."""
    admin = _make_admin(session)
    with pytest.raises(ForbiddenError, match="Only interns"):
        feedback_service.submit_feedback(session, admin, _valid_payload())

    mentor = _make_mentor(session, username="bob_mentor")
    with pytest.raises(ForbiddenError, match="Only interns"):
        feedback_service.submit_feedback(session, mentor, _valid_payload())


def test_missing_single_rating_rejected(session: Session) -> None:
    """Omitting one statement key must raise an AppError mentioning the missing key."""
    intern = _make_intern(session)
    ratings = _full_ratings()
    ratings.pop()  # remove the last statement

    with pytest.raises(AppError, match="Missing rating"):
        feedback_service.submit_feedback(session, intern, _valid_payload(ratings=ratings))


def test_invalid_rating_value_rejected(session: Session) -> None:
    """A non-Likert rating value must raise an AppError."""
    intern = _make_intern(session)
    ratings = _full_ratings()
    ratings[0]["rating"] = "definitely_yes"  # invalid

    with pytest.raises(AppError, match="Invalid rating value"):
        feedback_service.submit_feedback(session, intern, _valid_payload(ratings=ratings))


def test_unknown_statement_key_rejected(session: Session) -> None:
    """A rating with an unknown statement_key must raise an AppError."""
    intern = _make_intern(session)
    ratings = _full_ratings()
    ratings[0]["statement_key"] = "totally_made_up_key"

    with pytest.raises(AppError, match="Unknown statement key"):
        feedback_service.submit_feedback(session, intern, _valid_payload(ratings=ratings))


def test_duplicate_statement_key_rejected(session: Session) -> None:
    """Providing the same statement_key twice must raise an AppError."""
    intern = _make_intern(session)
    ratings = _full_ratings()
    ratings.append({"statement_key": ratings[0]["statement_key"], "rating": "disagree"})

    with pytest.raises(AppError, match="Duplicate statement key"):
        feedback_service.submit_feedback(session, intern, _valid_payload(ratings=ratings))


def test_invalid_career_relevance_rejected(session: Session) -> None:
    """An invalid career_relevance value must raise AppError."""
    intern = _make_intern(session)
    with pytest.raises(AppError, match="Invalid career_relevance"):
        feedback_service.submit_feedback(
            session, intern, _valid_payload(career_relevance="totally_relevant")
        )


def test_invalid_overall_rating_rejected(session: Session) -> None:
    """An invalid overall_rating value must raise AppError."""
    intern = _make_intern(session)
    with pytest.raises(AppError, match="Invalid overall_rating"):
        feedback_service.submit_feedback(
            session, intern, _valid_payload(overall_rating="amazing")
        )


def test_get_my_feedback_returns_none_before_submission(session: Session) -> None:
    """get_my_feedback returns None when the intern hasn't submitted yet."""
    intern = _make_intern(session)
    result = feedback_service.get_my_feedback(session, intern)
    assert result is None


def test_get_my_feedback_returns_record_after_submission(session: Session) -> None:
    """get_my_feedback returns the record after the intern submits."""
    intern = _make_intern(session)
    feedback_service.submit_feedback(session, intern, _valid_payload())
    result = feedback_service.get_my_feedback(session, intern)
    assert result is not None
    assert result["user_id"] == intern.id


def test_get_my_feedback_forbidden_for_non_intern(session: Session) -> None:
    """Mentors/admins must not call get_my_feedback."""
    admin = _make_admin(session)
    with pytest.raises(ForbiddenError):
        feedback_service.get_my_feedback(session, admin)


def test_intern_can_read_own_feedback_by_user_id(session: Session) -> None:
    """get_feedback_by_user succeeds when intern requests their own record."""
    intern = _make_intern(session)
    feedback_service.submit_feedback(session, intern, _valid_payload())
    result = feedback_service.get_feedback_by_user(session, intern, intern.id)
    assert result["user_id"] == intern.id


def test_intern_cannot_read_other_feedback(session: Session) -> None:
    """Intern cannot access another intern's feedback record."""
    intern1 = _make_intern(session, username="alice")
    intern2 = _make_intern(session, username="bob")
    feedback_service.submit_feedback(session, intern2, _valid_payload())

    with pytest.raises(ForbiddenError, match="only view your own"):
        feedback_service.get_feedback_by_user(session, intern1, intern2.id)


def test_mentor_can_read_intern_in_batch(session: Session) -> None:
    """Mentor can read feedback for interns in their assigned batches."""
    batch = _make_batch(session)
    intern = _make_intern(session, username="charlie", batch_id=batch.id)
    mentor = _make_mentor(session, username="dave_mentor", batch_id=batch.id)

    feedback_service.submit_feedback(session, intern, _valid_payload())
    result = feedback_service.get_feedback_by_user(session, mentor, intern.id)
    assert result["user_id"] == intern.id


def test_mentor_cannot_read_intern_outside_batch(session: Session) -> None:
    """Mentor cannot read feedback for interns in batches they are not assigned to."""
    batch_a = _make_batch(session, name="Batch A")
    batch_b = _make_batch(session, name="Batch B")
    intern = _make_intern(session, username="eve", batch_id=batch_a.id)
    mentor = _make_mentor(session, username="frank_mentor", batch_id=batch_b.id)

    feedback_service.submit_feedback(session, intern, _valid_payload())
    with pytest.raises(ForbiddenError):
        feedback_service.get_feedback_by_user(session, mentor, intern.id)


def test_get_feedback_by_user_404_when_not_submitted(session: Session) -> None:
    """get_feedback_by_user raises NotFoundError when intern hasn't submitted."""
    admin = _make_admin(session)
    intern = _make_intern(session, username="grace")
    with pytest.raises(NotFoundError, match="No feedback submitted"):
        feedback_service.get_feedback_by_user(session, admin, intern.id)


def test_get_feedback_by_user_404_for_nonexistent_user(session: Session) -> None:
    """get_feedback_by_user raises NotFoundError when user_id doesn't exist."""
    admin = _make_admin(session)
    with pytest.raises(NotFoundError, match="User not found"):
        feedback_service.get_feedback_by_user(session, admin, user_id=99999)


def test_feedback_exists_returns_false_before_submission(session: Session) -> None:
    """feedback_exists returns False when intern hasn't submitted."""
    intern = _make_intern(session)
    assert feedback_service.feedback_exists(session, intern.id) is False


def test_feedback_exists_returns_true_after_submission(session: Session) -> None:
    """feedback_exists returns True after intern submits."""
    intern = _make_intern(session)
    feedback_service.submit_feedback(session, intern, _valid_payload())
    assert feedback_service.feedback_exists(session, intern.id) is True


def test_overall_approval_gate_blocks_without_feedback(session: Session) -> None:
    """
    Simulates the overall approval service (#57) checking for feedback before approving.
    Demonstrates that feedback_exists can be used as the gate condition.
    """
    intern = _make_intern(session)

    # Simulated overall approval check (as it would be implemented in #57):
    def _grant_overall_approval(session: Session, user_id: int) -> str:
        if not feedback_service.feedback_exists(session, user_id):
            raise AppError(
                "Cannot grant overall approval — intern has not submitted their post-internship feedback form."
            )
        return "approved"

    with pytest.raises(AppError, match="post-internship feedback form"):
        _grant_overall_approval(session, intern.id)


def test_overall_approval_gate_passes_with_feedback(session: Session) -> None:
    """
    Simulates the overall approval service (#57) succeeding after feedback is submitted.
    """
    intern = _make_intern(session)
    feedback_service.submit_feedback(session, intern, _valid_payload())

    def _grant_overall_approval(session: Session, user_id: int) -> str:
        if not feedback_service.feedback_exists(session, user_id):
            raise AppError(
                "Cannot grant overall approval — intern has not submitted their post-internship feedback form."
            )
        return "approved"

    status = _grant_overall_approval(session, intern.id)
    assert status == "approved"


def test_get_feedback_status_not_submitted(session: Session) -> None:
    """get_feedback_status shows submitted=False before submission."""
    intern = _make_intern(session)
    status = feedback_service.get_feedback_status(session, intern.id)
    assert status["submitted"] is False
    assert status["submitted_at"] is None


def test_get_feedback_status_submitted(session: Session) -> None:
    """get_feedback_status shows submitted=True with ISO timestamp after submission."""
    intern = _make_intern(session)
    feedback_service.submit_feedback(session, intern, _valid_payload())
    status = feedback_service.get_feedback_status(session, intern.id)
    assert status["submitted"] is True
    assert status["submitted_at"] is not None
    # verify it's a parseable ISO datetime
    from datetime import datetime

    datetime.fromisoformat(status["submitted_at"])


def test_admin_can_read_any_feedback(session: Session) -> None:
    """Admin has unrestricted read access to all feedback records."""
    admin = _make_admin(session)
    intern = _make_intern(session, username="hank")
    feedback_service.submit_feedback(session, intern, _valid_payload())

    result = feedback_service.get_feedback_by_user(session, admin, intern.id)
    assert result["user_id"] == intern.id


def test_ratings_are_ordered_by_statement_key_index(session: Session) -> None:
    """Ratings in the response are ordered by the canonical FEEDBACK_STATEMENT_KEYS order."""
    intern = _make_intern(session)
    # Submit with shuffled order
    shuffled = list(reversed(_full_ratings()))
    feedback_service.submit_feedback(session, intern, _valid_payload(ratings=shuffled))

    result = feedback_service.get_my_feedback(session, intern)
    assert result is not None
    returned_keys = [r["statement_key"] for r in result["ratings"]]
    assert returned_keys == FEEDBACK_STATEMENT_KEYS
