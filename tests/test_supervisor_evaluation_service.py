from __future__ import annotations

import os

import pytest
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

from internship_activity_tracker.application.batch_service import create_batch
from internship_activity_tracker.application.exceptions import ConflictError
from internship_activity_tracker.application.supervisor_evaluation_service import (
    PARAMETER_KEY_GIVES_PROFESSIONAL_APPEARANCE,
    create_evaluation,
    form_for_intern,
    get_evaluation,
    parameter_metadata,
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


def _make_user(session, name, role, **kw):
    user = User(name=name, corpus_username=name.lower(), role=role, **kw)
    session.add(user)
    session.flush()
    return user


def _make_batch(session, admin, name="Summer 2026"):
    return create_batch(session, admin, name=name, start_date=None, end_date=None)


def _give_batch_access(session, mentor, batch_id):
    session.add(MentorBatch(mentor_id=mentor.id, batch_id=batch_id))
    session.flush()


def _rating(rating="good", parameter_key=PARAMETER_KEY_GIVES_PROFESSIONAL_APPEARANCE):
    return [{"parameter_key": parameter_key, "rating": rating, "comment": "Prepared and clear."}]


class TestSupervisorEvaluationProfessionalAppearance:
    def test_parameter_metadata_exposes_professional_appearance_label_scale_and_signals(self):
        parameters = parameter_metadata()
        professional = next(
            item for item in parameters if item["parameter_key"] == PARAMETER_KEY_GIVES_PROFESSIONAL_APPEARANCE
        )

        assert professional["label"] == "Gives a professional appearance"
        assert professional["scale"] == ["needs_improvement", "satisfactory", "good", "excellent"]
        assert "standup_audio_presentation_quality" in professional["supporting_signal_keys"]
        assert professional["supporting_signals"][0]["read_only"] is True

    def test_mentor_can_rate_professional_appearance(self, session):
        admin = _make_user(session, "Admin", "admin")
        batch = _make_batch(session, admin)
        mentor = _make_user(session, "Mentor", "mentor", batch_id=batch["id"])
        intern = _make_user(session, "Intern", "intern", batch_id=batch["id"])
        _give_batch_access(session, mentor, batch["id"])

        evaluation = create_evaluation(session, mentor, intern_id=intern.id, ratings=_rating("excellent"))

        assert evaluation["ratings"][0]["parameter_key"] == PARAMETER_KEY_GIVES_PROFESSIONAL_APPEARANCE
        assert evaluation["ratings"][0]["label"] == "Gives a professional appearance"
        assert evaluation["ratings"][0]["rating"] == "excellent"
        assert evaluation["ratings"][0]["supporting_signals"][0]["signal_key"] == "standup_audio_presentation_quality"

    def test_read_only_view_includes_professional_appearance_label(self, session):
        admin = _make_user(session, "Admin", "admin")
        batch = _make_batch(session, admin)
        mentor = _make_user(session, "Mentor", "mentor", batch_id=batch["id"])
        intern = _make_user(session, "Intern", "intern", batch_id=batch["id"])
        _give_batch_access(session, mentor, batch["id"])
        created = create_evaluation(session, mentor, intern_id=intern.id, ratings=_rating("satisfactory"))

        evaluation = get_evaluation(session, intern, created["id"])

        assert evaluation["ratings"][0]["label"] == "Gives a professional appearance"
        assert evaluation["ratings"][0]["scale"] == ["needs_improvement", "satisfactory", "good", "excellent"]

    def test_form_for_intern_includes_supporting_signals(self, session):
        admin = _make_user(session, "Admin", "admin")
        batch = _make_batch(session, admin)
        mentor = _make_user(session, "Mentor", "mentor", batch_id=batch["id"])
        intern = _make_user(session, "Intern", "intern", batch_id=batch["id"])
        _give_batch_access(session, mentor, batch["id"])

        form = form_for_intern(session, mentor, intern.id)

        assert form["parameters"][0]["label"] == "Gives a professional appearance"
        assert form["parameters"][0]["supporting_signals"][0]["source"] == "corpus.swecha.org"

    def test_unknown_parameter_key_is_rejected(self, session):
        admin = _make_user(session, "Admin", "admin")
        batch = _make_batch(session, admin)
        mentor = _make_user(session, "Mentor", "mentor", batch_id=batch["id"])
        intern = _make_user(session, "Intern", "intern", batch_id=batch["id"])
        _give_batch_access(session, mentor, batch["id"])

        with pytest.raises(ConflictError, match="Unsupported supervisor evaluation parameter_key"):
            create_evaluation(session, mentor, intern_id=intern.id, ratings=_rating(parameter_key="unknown_parameter"))

    def test_rating_must_use_shared_four_point_scale(self, session):
        admin = _make_user(session, "Admin", "admin")
        batch = _make_batch(session, admin)
        mentor = _make_user(session, "Mentor", "mentor", batch_id=batch["id"])
        intern = _make_user(session, "Intern", "intern", batch_id=batch["id"])
        _give_batch_access(session, mentor, batch["id"])

        with pytest.raises(ConflictError, match="rating must be one of"):
            create_evaluation(session, mentor, intern_id=intern.id, ratings=_rating("average"))
