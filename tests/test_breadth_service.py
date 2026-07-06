"""Integration tests for breadth_service.

These tests require a running PostgreSQL instance (DATABASE_URL).
They are skipped automatically when the DB is unreachable (see conftest.py).
"""

from __future__ import annotations

import os

import pytest
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

from internship_activity_tracker.application.batch_service import create_batch
from internship_activity_tracker.application.breadth_service import (
    get_code_breadth,
    get_combined_breadth,
    get_corpus_breadth,
    get_learning_breadth,
    get_org_activity_breadth,
)
from internship_activity_tracker.application.exceptions import ConflictError, ForbiddenError, NotFoundError
from internship_activity_tracker.infrastructure.corpus.client import CorpusClient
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


def _make_user(session, name, role="intern", **kw):
    u = User(name=name, corpus_username=name.lower(), role=role, **kw)
    session.add(u)
    session.flush()
    return u


class TestOrgActivityBreadth:
    def test_always_zero_for_self(self, session):
        alice = _make_user(session, "Alice")
        result = get_org_activity_breadth(session, alice)
        assert result["user_id"] == alice.id
        assert result["hackathon_participations"] == 0
        assert result["distinct_activity_keys"] == []
        assert result["distinct_org_activities_participated"] == 0

    def test_admin_can_view_others(self, session):
        admin = _make_user(session, "Admin", role="admin")
        alice = _make_user(session, "Alice")
        result = get_org_activity_breadth(session, admin, user_id=alice.id)
        assert result["user_id"] == alice.id

    def test_intern_cannot_view_others(self, session):
        alice = _make_user(session, "Alice")
        bob = _make_user(session, "Bob")
        with pytest.raises(ForbiddenError):
            get_org_activity_breadth(session, alice, user_id=bob.id)

    def test_mentor_with_batch_access_can_view(self, session):
        admin = _make_user(session, "Admin", role="admin")
        batch = create_batch(session, admin, name="Summer 2026", start_date=None, end_date=None)
        mentor = _make_user(session, "Mentor", role="mentor", batch_id=batch["id"])
        session.add(MentorBatch(mentor_id=mentor.id, batch_id=batch["id"]))
        intern = _make_user(session, "Intern", batch_id=batch["id"])
        session.flush()

        result = get_org_activity_breadth(session, mentor, user_id=intern.id)
        assert result["user_id"] == intern.id

    def test_mentor_without_batch_access_rejected(self, session):
        admin = _make_user(session, "Admin", role="admin")
        batch = create_batch(session, admin, name="Summer 2026", start_date=None, end_date=None)
        mentor = _make_user(session, "Mentor", role="mentor")  # no batch access
        intern = _make_user(session, "Intern", batch_id=batch["id"])
        session.flush()

        with pytest.raises(ForbiddenError):
            get_org_activity_breadth(session, mentor, user_id=intern.id)

    def test_nonexistent_user_raises(self, session):
        admin = _make_user(session, "Admin", role="admin")
        with pytest.raises(NotFoundError):
            get_org_activity_breadth(session, admin, user_id=99999)


# ── Code breadth ──


class FakeGLClient:
    def _run_sync(self, coro, timeout=60):
        import asyncio

        return asyncio.run(coro)


class TestCodeBreadth:
    def test_excludes_primary_and_personal_projects(self, session, monkeypatch):
        alice = _make_user(session, "Alice", gitlab_username="alice_gl")

        async def fake_combined(client, username):
            projects = {
                "personal": [{"id": 1, "name": "alice_gl-profile", "name_with_namespace": "alice_gl/profile"}],
                "contributed": [
                    {"id": 2, "name": "team-repo", "name_with_namespace": "batch1/team-repo"},
                    {"id": 3, "name": "side-project", "name_with_namespace": "group/side-project"},
                ],
                "all": [],
            }
            return {"username": username}, projects, []

        monkeypatch.setattr(
            "internship_activity_tracker.application.breadth_service.get_user_profile_combined_async", fake_combined
        )

        result = get_code_breadth(session, alice, FakeGLClient(), primary_project_ids=[2])
        assert result["distinct_projects_contributed_to"] == 1
        assert result["projects"][0]["id"] == 3

    def test_no_gitlab_username_raises(self, session):
        alice = _make_user(session, "Alice")
        with pytest.raises(ConflictError, match="GitLab username"):
            get_code_breadth(session, alice, FakeGLClient())


# ── Corpus breadth ──


class FakeCorpusClient(CorpusClient):
    def __init__(self, records, standup_category_id=None):
        super().__init__()
        self._records = records
        self._standup_category_id = standup_category_id

    def fetch_records(self, user_id, start_date=None, end_date=None):
        return self._records

    def resolve_standup_category_ids(self):
        if self._standup_category_id is None:
            raise Exception("categories unavailable")
        return {"Stand-Up": self._standup_category_id, "Internship": "internship-id"}


class TestCorpusBreadth:
    def test_excludes_standup_audio_category(self, session):
        alice = _make_user(session, "Alice")
        records = [
            {"id": "1", "media_type": "audio", "category_ids": ["standup-id"], "file_url": "a.mp3"},
            {"id": "2", "media_type": "image", "category_ids": [], "file_url": "b.png"},
            {"id": "3", "media_type": "text", "category_ids": [], "file_url": "c.txt"},
        ]
        client = FakeCorpusClient(records, standup_category_id="standup-id")

        result = get_corpus_breadth(session, alice, client)
        assert result["distinct_corpus_content_categories"] == 2
        assert result["categories"] == ["image", "text"]

    def test_no_category_resolution_includes_everything(self, session):
        alice = _make_user(session, "Alice")
        records = [{"id": "1", "media_type": "audio", "file_url": "a.mp3"}]
        client = FakeCorpusClient(records, standup_category_id=None)

        result = get_corpus_breadth(session, alice, client)
        assert result["categories"] == ["audio"]


# ── Learning breadth ──


class FakeMoodleClientForBreadth:
    def __init__(self, user=None, enrolled=None):
        self._user = user
        self._enrolled = enrolled or []

    def get_user_by_email(self, email):
        return self._user

    def get_enrolled_courses(self, userid):
        return self._enrolled


class TestLearningBreadth:
    def test_excludes_required_training_courses(self, session, monkeypatch):
        monkeypatch.setenv("MOODLE_TRAINING_COURSE_IDS", "1")
        alice = _make_user(session, "Alice", email="alice@example.com")
        client = FakeMoodleClientForBreadth(
            user={"id": 42},
            enrolled=[
                {"id": 1, "fullname": "Onboarding"},
                {"id": 2, "fullname": "Extra Elective"},
            ],
        )
        result = get_learning_breadth(session, alice, client)
        assert result["distinct_courses_beyond_required"] == 1
        assert result["courses"][0]["course_id"] == 2

    def test_no_email_raises(self, session):
        alice = _make_user(session, "Alice")
        with pytest.raises(ConflictError, match="email"):
            get_learning_breadth(session, alice, FakeMoodleClientForBreadth())

    def test_no_moodle_account_raises(self, session):
        alice = _make_user(session, "Alice", email="alice@example.com")
        with pytest.raises(NotFoundError):
            get_learning_breadth(session, alice, FakeMoodleClientForBreadth(user=None))


# ── Combined breadth ──


class TestCombinedBreadth:
    def test_sums_all_dimensions(self, session, monkeypatch):
        monkeypatch.setenv("MOODLE_TRAINING_COURSE_IDS", "1")
        alice = _make_user(session, "Alice", gitlab_username="alice_gl", email="alice@example.com")

        async def fake_combined(client, username):
            return (
                {"username": username},
                {"personal": [], "contributed": [{"id": 9, "name": "x", "name_with_namespace": "g/x"}], "all": []},
                [],
            )

        monkeypatch.setattr(
            "internship_activity_tracker.application.breadth_service.get_user_profile_combined_async", fake_combined
        )

        corpus_client = FakeCorpusClient(
            [{"id": "1", "media_type": "image", "category_ids": [], "file_url": "b.png"}], standup_category_id=None
        )
        moodle_client = FakeMoodleClientForBreadth(user={"id": 42}, enrolled=[{"id": 2, "fullname": "Extra"}])

        result = get_combined_breadth(
            session,
            alice,
            gl_client=FakeGLClient(),
            corpus_client=corpus_client,
            moodle_client=moodle_client,
        )
        assert result["code_breadth"] == 1
        assert result["corpus_breadth"] == 1
        assert result["learning_breadth"] == 1
        assert result["org_activity_breadth"] == 0
        assert result["contribution_breadth_score"] == 3

    def test_missing_integrations_degrade_to_zero(self, session):
        alice = _make_user(session, "Alice")
        result = get_combined_breadth(session, alice, gl_client=None, corpus_client=None, moodle_client=None)
        assert result["contribution_breadth_score"] == 0
