"""Integration tests for the skill-assessment service.

These tests require a running PostgreSQL instance (DATABASE_URL).
They are skipped automatically when the DB is unreachable (see conftest.py).
"""

from __future__ import annotations

import os

import pytest
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

from internship_activity_tracker.application.batch_service import create_batch
from internship_activity_tracker.application.exceptions import (
    AppError,
    ConflictError,
    ForbiddenError,
    NotFoundError,
)
from internship_activity_tracker.application.skill_assessment_service import (
    compute_skill_growth,
    list_assessments,
    submit_phase_assessment,
)
from internship_activity_tracker.infrastructure.database import Base
from internship_activity_tracker.infrastructure.models import MentorBatch, SkillAssessment, User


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


def _ratings(*pairs):
    return [{"skill_name": name, "proficiency": level} for name, level in pairs]


# ── submit_phase_assessment ──


class TestSubmitPhaseAssessment:
    def test_intern_submits_baseline(self, session):
        intern = _make_user(session, "Intern", "intern")
        rows = submit_phase_assessment(
            session, intern, "baseline", _ratings(("Python", "beginner"), ("SQL", "intermediate"))
        )
        assert len(rows) == 2
        assert {r["skill_name"] for r in rows} == {"Python", "SQL"}
        assert all(r["phase"] == "baseline" for r in rows)
        assert all(r["user_id"] == intern.id for r in rows)
        assert all(r["assessed_at"] for r in rows)

    def test_intern_submits_final(self, session):
        intern = _make_user(session, "Intern", "intern")
        submit_phase_assessment(session, intern, "baseline", _ratings(("Python", "beginner")))
        rows = submit_phase_assessment(session, intern, "final", _ratings(("Python", "expert")))
        assert rows[0]["phase"] == "final"
        assert rows[0]["proficiency"] == "expert"

    def test_phase_is_immutable(self, session):
        intern = _make_user(session, "Intern", "intern")
        submit_phase_assessment(session, intern, "baseline", _ratings(("Python", "beginner")))
        with pytest.raises(ConflictError, match="already been submitted"):
            submit_phase_assessment(session, intern, "baseline", _ratings(("Python", "advanced")))

    def test_phase_case_and_whitespace_normalized(self, session):
        intern = _make_user(session, "Intern", "intern")
        rows = submit_phase_assessment(session, intern, "  BASELINE ", _ratings(("Python", " Beginner ")))
        assert rows[0]["phase"] == "baseline"
        assert rows[0]["proficiency"] == "beginner"

    def test_invalid_phase_raises(self, session):
        intern = _make_user(session, "Intern", "intern")
        with pytest.raises(AppError, match="Invalid phase"):
            submit_phase_assessment(session, intern, "midpoint", _ratings(("Python", "beginner")))

    def test_invalid_proficiency_raises(self, session):
        intern = _make_user(session, "Intern", "intern")
        with pytest.raises(AppError, match="Invalid proficiency"):
            submit_phase_assessment(session, intern, "baseline", _ratings(("Python", "guru")))

    def test_empty_ratings_raises(self, session):
        intern = _make_user(session, "Intern", "intern")
        with pytest.raises(AppError, match="At least one skill rating"):
            submit_phase_assessment(session, intern, "baseline", [])

    def test_empty_skill_name_raises(self, session):
        intern = _make_user(session, "Intern", "intern")
        with pytest.raises(AppError, match="cannot be empty"):
            submit_phase_assessment(session, intern, "baseline", _ratings(("   ", "beginner")))

    def test_duplicate_skill_in_payload_raises(self, session):
        intern = _make_user(session, "Intern", "intern")
        with pytest.raises(AppError, match="Duplicate skill"):
            submit_phase_assessment(
                session, intern, "baseline", _ratings(("Python", "beginner"), ("python", "advanced"))
            )

    def test_admin_submits_on_behalf(self, session):
        admin = _make_user(session, "Admin", "admin")
        intern = _make_user(session, "Intern", "intern")
        rows = submit_phase_assessment(session, admin, "baseline", _ratings(("Python", "beginner")), user_id=intern.id)
        assert rows[0]["user_id"] == intern.id

    def test_non_admin_cannot_submit_for_others(self, session):
        intern = _make_user(session, "Intern", "intern")
        other = _make_user(session, "Other", "intern")
        with pytest.raises(ForbiddenError, match="only submit your own"):
            submit_phase_assessment(session, intern, "baseline", _ratings(("Python", "beginner")), user_id=other.id)

    def test_submit_for_missing_user_raises(self, session):
        admin = _make_user(session, "Admin", "admin")
        with pytest.raises(NotFoundError, match="not found"):
            submit_phase_assessment(session, admin, "baseline", _ratings(("Python", "beginner")), user_id=99999)

    def test_baseline_and_final_coexist(self, session):
        intern = _make_user(session, "Intern", "intern")
        submit_phase_assessment(session, intern, "baseline", _ratings(("Python", "beginner")))
        submit_phase_assessment(session, intern, "final", _ratings(("Python", "advanced")))
        stored = session.query(SkillAssessment).filter_by(user_id=intern.id).all()
        assert {s.phase for s in stored} == {"baseline", "final"}


# ── compute_skill_growth ──


class TestComputeSkillGrowth:
    def test_per_skill_delta_and_summary(self, session):
        intern = _make_user(session, "Intern", "intern")
        submit_phase_assessment(
            session,
            intern,
            "baseline",
            _ratings(("Python", "beginner"), ("SQL", "intermediate"), ("Docker", "beginner")),
        )
        submit_phase_assessment(
            session,
            intern,
            "final",
            _ratings(("Python", "advanced"), ("SQL", "intermediate"), ("Kubernetes", "beginner")),
        )

        growth = compute_skill_growth(session, intern, intern.id)
        by_skill = {s["skill_name"]: s for s in growth["skills"]}

        assert by_skill["Python"]["delta"] == 2
        assert by_skill["Python"]["status"] == "improved"
        assert by_skill["SQL"]["delta"] == 0
        assert by_skill["SQL"]["status"] == "unchanged"
        # Docker rated at baseline only, not re-rated at final
        assert by_skill["Docker"]["status"] == "baseline_only"
        assert by_skill["Docker"]["delta"] is None
        # Kubernetes new at final
        assert by_skill["Kubernetes"]["status"] == "newly_added"
        assert by_skill["Kubernetes"]["baseline"] is None

        summary = growth["summary"]
        assert summary["improved"] == 1
        assert summary["unchanged"] == 1
        assert summary["baseline_only"] == 1
        assert summary["newly_added"] == 1
        assert summary["total_skills"] == 4
        assert growth["has_baseline"] is True
        assert growth["has_final"] is True

    def test_declined_status(self, session):
        intern = _make_user(session, "Intern", "intern")
        submit_phase_assessment(session, intern, "baseline", _ratings(("Python", "advanced")))
        submit_phase_assessment(session, intern, "final", _ratings(("Python", "beginner")))
        growth = compute_skill_growth(session, intern, intern.id)
        entry = growth["skills"][0]
        assert entry["status"] == "declined"
        assert entry["delta"] == -2

    def test_growth_with_no_assessments(self, session):
        intern = _make_user(session, "Intern", "intern")
        growth = compute_skill_growth(session, intern, intern.id)
        assert growth["skills"] == []
        assert growth["summary"]["total_skills"] == 0
        assert growth["has_baseline"] is False
        assert growth["has_final"] is False

    def test_growth_missing_user_raises(self, session):
        admin = _make_user(session, "Admin", "admin")
        with pytest.raises(NotFoundError, match="not found"):
            compute_skill_growth(session, admin, 99999)


# ── access control for viewing ──


class TestViewAccess:
    def test_admin_can_view(self, session):
        admin = _make_user(session, "Admin", "admin")
        intern = _make_user(session, "Intern", "intern")
        submit_phase_assessment(session, intern, "baseline", _ratings(("Python", "beginner")))
        growth = compute_skill_growth(session, admin, intern.id)
        assert growth["user_id"] == intern.id

    def test_mentor_with_batch_access_can_view(self, session):
        admin = _make_user(session, "Admin", "admin")
        batch = _make_batch(session, admin, "Summer 2025")
        mentor = _make_user(session, "Mentor", "mentor")
        _give_batch_access(session, mentor, batch["id"])
        intern = _make_user(session, "Intern", "intern", batch_id=batch["id"])
        submit_phase_assessment(session, intern, "baseline", _ratings(("Python", "beginner")))
        growth = compute_skill_growth(session, mentor, intern.id)
        assert growth["user_id"] == intern.id

    def test_mentor_without_batch_access_cannot_view(self, session):
        admin = _make_user(session, "Admin", "admin")
        batch = _make_batch(session, admin, "Summer 2025")
        mentor = _make_user(session, "Mentor", "mentor")  # no MentorBatch row
        intern = _make_user(session, "Intern", "intern", batch_id=batch["id"])
        submit_phase_assessment(session, intern, "baseline", _ratings(("Python", "beginner")))
        with pytest.raises(ForbiddenError, match="permission"):
            compute_skill_growth(session, mentor, intern.id)

    def test_other_intern_cannot_view(self, session):
        intern = _make_user(session, "Intern", "intern")
        other = _make_user(session, "Other", "intern")
        submit_phase_assessment(session, intern, "baseline", _ratings(("Python", "beginner")))
        with pytest.raises(ForbiddenError, match="permission"):
            compute_skill_growth(session, other, intern.id)


# ── list_assessments ──


class TestListAssessments:
    def test_list_all_and_filter_by_phase(self, session):
        intern = _make_user(session, "Intern", "intern")
        submit_phase_assessment(session, intern, "baseline", _ratings(("Python", "beginner"), ("SQL", "beginner")))
        submit_phase_assessment(session, intern, "final", _ratings(("Python", "advanced")))

        all_rows = list_assessments(session, intern, intern.id)
        assert len(all_rows) == 3

        baseline_only = list_assessments(session, intern, intern.id, phase="baseline")
        assert len(baseline_only) == 2
        assert all(r["phase"] == "baseline" for r in baseline_only)

    def test_list_forbidden_for_other_intern(self, session):
        intern = _make_user(session, "Intern", "intern")
        other = _make_user(session, "Other", "intern")
        submit_phase_assessment(session, intern, "baseline", _ratings(("Python", "beginner")))
        with pytest.raises(ForbiddenError, match="permission"):
            list_assessments(session, other, intern.id)
