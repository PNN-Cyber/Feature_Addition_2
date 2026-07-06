"""
Integration tests for the supervisor evaluation service.

These tests require a running PostgreSQL instance (DATABASE_URL).
They are skipped automatically when the DB is unreachable (see conftest.py).
"""

from __future__ import annotations

import os

import pytest
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

from internship_activity_tracker.application.exceptions import AppError
from internship_activity_tracker.application.supervisor_evaluation_service import (
    PARAMETER_LABELS,
    VALID_PARAMETERS,
    VALID_RATINGS,
    _serialise,
    get_allowed_parameters,
    get_evaluations_for_intern,
    submit_evaluation,
)
from internship_activity_tracker.infrastructure.database import Base
from internship_activity_tracker.infrastructure.models import User

# ── Fixtures ──────────────────────────────────────────────────────────────────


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


# ── Helpers ───────────────────────────────────────────────────────────────────


def _make_user(session, name: str, role: str) -> User:
    u = User(name=name, corpus_username=name.lower().replace(" ", "_"), role=role)
    session.add(u)
    session.flush()
    return u


# ── get_allowed_parameters ───────────────────────────────────────────────────


class TestGetAllowedParameters:
    def test_returns_list(self):
        params = get_allowed_parameters()
        assert isinstance(params, list)
        assert len(params) >= 1

    def test_shows_interest_in_work_present(self):
        params = get_allowed_parameters()
        keys = [p["parameter"] for p in params]
        assert "shows_interest_in_work" in keys

    def test_label_is_correct(self):
        params = get_allowed_parameters()
        entry = next(p for p in params if p["parameter"] == "shows_interest_in_work")
        assert entry["label"] == "Shows interest in work"

    def test_rating_options_are_four_point_scale(self):
        params = get_allowed_parameters()
        entry = next(p for p in params if p["parameter"] == "shows_interest_in_work")
        # pyrefly: ignore [bad-argument-type]
        assert set(entry["rating_options"]) == {
            "needs_improvement",
            "satisfactory",
            "good",
            "excellent",
        }


# ── submit_evaluation ────────────────────────────────────────────────────────


class TestSubmitEvaluation:
    def test_mentor_can_submit(self, session):
        mentor = _make_user(session, "Mentor", "mentor")
        intern = _make_user(session, "Intern", "intern")

        row = submit_evaluation(
            session,
            mentor=mentor,
            intern_id=intern.id,
            parameter="shows_interest_in_work",
            rating="good",
        )
        session.commit()

        assert row.id is not None
        assert row.intern_id == intern.id
        assert row.mentor_id == mentor.id
        assert row.parameter == "shows_interest_in_work"
        assert row.rating == "good"
        assert row.notes is None

    def test_admin_can_submit(self, session):
        admin = _make_user(session, "Admin", "admin")
        intern = _make_user(session, "Intern2", "intern")

        row = submit_evaluation(
            session,
            mentor=admin,
            intern_id=intern.id,
            parameter="shows_interest_in_work",
            rating="excellent",
            notes="Outstanding curiosity!",
        )
        session.commit()

        assert row.rating == "excellent"
        assert row.notes == "Outstanding curiosity!"

    def test_submit_with_all_valid_ratings(self, session):
        mentor = _make_user(session, "MentorRatings", "mentor")
        for i, rating in enumerate(VALID_RATINGS):
            intern = _make_user(session, f"Intern_{rating}_{i}", "intern")
            row = submit_evaluation(
                session,
                mentor=mentor,
                intern_id=intern.id,
                parameter="shows_interest_in_work",
                rating=rating,
            )
            session.commit()
            assert row.rating == rating

    def test_upsert_updates_existing_record(self, session):
        mentor = _make_user(session, "MentorUpsert", "mentor")
        intern = _make_user(session, "InternUpsert", "intern")

        row1 = submit_evaluation(
            session, mentor=mentor, intern_id=intern.id, parameter="shows_interest_in_work", rating="satisfactory"
        )
        session.commit()

        row2 = submit_evaluation(
            session,
            mentor=mentor,
            intern_id=intern.id,
            parameter="shows_interest_in_work",
            rating="excellent",
            notes="Updated rating",
        )
        session.commit()

        # Same ID — updated, not duplicated
        assert row1.id == row2.id
        assert row2.rating == "excellent"
        assert row2.notes == "Updated rating"

    def test_intern_cannot_submit(self, session):
        intern = _make_user(session, "InternCantSubmit", "intern")
        target = _make_user(session, "OtherIntern", "intern")

        with pytest.raises(AppError) as exc_info:
            submit_evaluation(
                session, mentor=intern, intern_id=target.id, parameter="shows_interest_in_work", rating="good"
            )
        assert exc_info.value.status_code == 403

    def test_invalid_parameter_raises(self, session):
        mentor = _make_user(session, "MentorBadParam", "mentor")
        intern = _make_user(session, "InternBadParam", "intern")

        with pytest.raises(AppError) as exc_info:
            submit_evaluation(
                session, mentor=mentor, intern_id=intern.id, parameter="invalid_parameter_xyz", rating="good"
            )
        assert exc_info.value.status_code == 400
        assert "Invalid parameter" in exc_info.value.message

    def test_invalid_rating_raises(self, session):
        mentor = _make_user(session, "MentorBadRating", "mentor")
        intern = _make_user(session, "InternBadRating", "intern")

        with pytest.raises(AppError) as exc_info:
            submit_evaluation(
                session, mentor=mentor, intern_id=intern.id, parameter="shows_interest_in_work", rating="average"
            )
        assert exc_info.value.status_code == 400
        assert "Invalid rating" in exc_info.value.message

    def test_nonexistent_intern_raises(self, session):
        mentor = _make_user(session, "MentorNoIntern", "mentor")

        with pytest.raises(AppError) as exc_info:
            submit_evaluation(
                session, mentor=mentor, intern_id=99999, parameter="shows_interest_in_work", rating="good"
            )
        assert exc_info.value.status_code == 404

    def test_evaluating_non_intern_raises(self, session):
        mentor = _make_user(session, "MentorEvalMentor", "mentor")
        other_mentor = _make_user(session, "OtherMentor", "mentor")

        with pytest.raises(AppError) as exc_info:
            submit_evaluation(
                session, mentor=mentor, intern_id=other_mentor.id, parameter="shows_interest_in_work", rating="good"
            )
        assert exc_info.value.status_code == 400

    def test_created_at_and_updated_at_are_set(self, session):
        mentor = _make_user(session, "MentorTimestamp", "mentor")
        intern = _make_user(session, "InternTimestamp", "intern")

        row = submit_evaluation(
            session, mentor=mentor, intern_id=intern.id, parameter="shows_interest_in_work", rating="good"
        )
        session.commit()

        assert row.created_at is not None
        assert row.updated_at is not None


# ── get_evaluations_for_intern ────────────────────────────────────────────────


class TestGetEvaluationsForIntern:
    def test_returns_empty_list_when_none(self, session):
        intern = _make_user(session, "InternNoEval", "intern")
        rows = get_evaluations_for_intern(session, intern.id)
        assert rows == []

    def test_returns_submitted_evaluation(self, session):
        mentor = _make_user(session, "MentorList", "mentor")
        intern = _make_user(session, "InternList", "intern")

        submit_evaluation(
            session, mentor=mentor, intern_id=intern.id, parameter="shows_interest_in_work", rating="satisfactory"
        )
        session.commit()

        rows = get_evaluations_for_intern(session, intern.id)
        assert len(rows) == 1
        assert rows[0].parameter == "shows_interest_in_work"
        assert rows[0].rating == "satisfactory"

    def test_multiple_mentors_evaluating_same_intern(self, session):
        mentor1 = _make_user(session, "Mentor1List", "mentor")
        mentor2 = _make_user(session, "Mentor2List", "mentor")
        intern = _make_user(session, "InternMultiMentors", "intern")

        submit_evaluation(
            session, mentor=mentor1, intern_id=intern.id, parameter="shows_interest_in_work", rating="good"
        )
        submit_evaluation(
            session, mentor=mentor2, intern_id=intern.id, parameter="shows_interest_in_work", rating="excellent"
        )
        session.commit()

        rows = get_evaluations_for_intern(session, intern.id)
        assert len(rows) == 2
        ratings = {r.rating for r in rows}
        assert ratings == {"good", "excellent"}


# ── _serialise helper ─────────────────────────────────────────────────────────


class TestSerialise:
    def test_serialise_produces_correct_keys(self, session):
        mentor = _make_user(session, "MentorSerial", "mentor")
        intern = _make_user(session, "InternSerial", "intern")

        row = submit_evaluation(
            session, mentor=mentor, intern_id=intern.id, parameter="shows_interest_in_work", rating="good"
        )
        session.commit()

        data = _serialise(row)
        required_keys = {
            "id",
            "intern_id",
            "mentor_id",
            "parameter",
            "parameter_label",
            "rating",
            "rating_label",
            "notes",
            "signals",
            "created_at",
            "updated_at",
        }
        assert required_keys.issubset(data.keys())
        assert data["parameter_label"] == "Shows interest in work"
        assert data["rating_label"] == "Good"

    def test_serialise_unknown_parameter_uses_key_as_label(self, session):
        """Future-proofing: unknown parameters fall back to raw key as label."""
        mentor = _make_user(session, "MentorFuture", "mentor")
        intern = _make_user(session, "InternFuture", "intern")

        row = submit_evaluation(
            session, mentor=mentor, intern_id=intern.id, parameter="shows_interest_in_work", rating="good"
        )
        session.commit()

        # Simulate an unknown parameter label lookup
        from internship_activity_tracker.application import supervisor_evaluation_service as svc

        original = svc.PARAMETER_LABELS.copy()
        svc.PARAMETER_LABELS.clear()
        try:
            data = _serialise(row)
            assert data["parameter_label"] == "shows_interest_in_work"
        finally:
            svc.PARAMETER_LABELS.update(original)


# ── Regression: existing parameters / constants ───────────────────────────────


class TestConstants:
    def test_valid_parameters_includes_shows_interest_in_work(self):
        assert "shows_interest_in_work" in VALID_PARAMETERS

    def test_parameter_labels_has_entry(self):
        assert "shows_interest_in_work" in PARAMETER_LABELS
        assert PARAMETER_LABELS["shows_interest_in_work"] == "Shows interest in work"

    def test_four_point_rating_scale_complete(self):
        assert set(VALID_RATINGS) == {"needs_improvement", "satisfactory", "good", "excellent"}
