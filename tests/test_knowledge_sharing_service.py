"""Integration tests for knowledge_sharing_service.

These tests require a running PostgreSQL instance (DATABASE_URL).
They are skipped automatically when the DB is unreachable (see conftest.py).
"""

from __future__ import annotations

import os

import pytest
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

from internship_activity_tracker.application.exceptions import ConflictError, ForbiddenError
from internship_activity_tracker.application.knowledge_sharing_service import (
    detect_events,
    give_peer_kudos,
    list_events,
)
from internship_activity_tracker.infrastructure.database import Base
from internship_activity_tracker.infrastructure.models import Batch, Team, TeamMembership, User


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


def _make_team_with_members(session, name, *users):
    batch = Batch(name=f"{name}-batch", date="2026-01-01")
    session.add(batch)
    session.flush()
    team = Team(name=name, batch_id=batch.id, start_date="2026-01-01")
    session.add(team)
    session.flush()
    for u in users:
        session.add(TeamMembership(user_id=u.id, team_id=team.id, joined_at="2026-01-01"))
        u.team_id = team.id
    session.flush()
    return team


# ── give_peer_kudos ──


class TestPeerKudos:
    def test_teammate_can_give_kudos(self, session):
        alice = _make_user(session, "Alice")
        bob = _make_user(session, "Bob")
        _make_team_with_members(session, "Team A", alice, bob)

        result = give_peer_kudos(session, alice, bob.id, "Thanks for the help!")
        assert result["helper_user_id"] == alice.id
        assert result["recipient_user_id"] == bob.id
        assert result["source_type"] == "peer_kudos"
        assert result["note"] == "Thanks for the help!"

    def test_former_teammate_can_give_kudos(self, session):
        alice = _make_user(session, "Alice")
        bob = _make_user(session, "Bob")
        team = _make_team_with_members(session, "Team A", alice, bob)
        # Bob leaves the team but the membership history remains
        session.query(TeamMembership).filter_by(user_id=bob.id, team_id=team.id).update({"left_at": "2026-02-01"})
        bob.team_id = None
        session.flush()

        result = give_peer_kudos(session, alice, bob.id, "Thanks!")
        assert result["recipient_user_id"] == bob.id

    def test_non_teammate_rejected(self, session):
        alice = _make_user(session, "Alice")
        bob = _make_user(session, "Bob")
        with pytest.raises(ForbiddenError, match="current or former teammate"):
            give_peer_kudos(session, alice, bob.id, "Thanks!")

    def test_self_kudos_rejected(self, session):
        alice = _make_user(session, "Alice")
        with pytest.raises(ConflictError, match="yourself"):
            give_peer_kudos(session, alice, alice.id, "Thanks me!")

    def test_empty_note_rejected(self, session):
        alice = _make_user(session, "Alice")
        bob = _make_user(session, "Bob")
        _make_team_with_members(session, "Team A", alice, bob)
        with pytest.raises(ConflictError, match="required"):
            give_peer_kudos(session, alice, bob.id, "   ")


# ── list_events ──


class TestListEvents:
    def test_intern_sees_own_given_and_received(self, session):
        alice = _make_user(session, "Alice")
        bob = _make_user(session, "Bob")
        carol = _make_user(session, "Carol")
        _make_team_with_members(session, "Team A", alice, bob, carol)

        give_peer_kudos(session, alice, bob.id, "thanks bob")
        give_peer_kudos(session, carol, alice.id, "thanks alice")
        give_peer_kudos(session, bob, carol.id, "thanks carol")  # unrelated to alice

        results = list_events(session, alice)
        assert len(results) == 2

    def test_direction_filter(self, session):
        alice = _make_user(session, "Alice")
        bob = _make_user(session, "Bob")
        _make_team_with_members(session, "Team A", alice, bob)
        give_peer_kudos(session, alice, bob.id, "thanks bob")

        given = list_events(session, alice, direction="given")
        received = list_events(session, alice, direction="received")
        assert len(given) == 1
        assert len(received) == 0

    def test_intern_cannot_view_others_events(self, session):
        alice = _make_user(session, "Alice")
        bob = _make_user(session, "Bob")
        with pytest.raises(ForbiddenError):
            list_events(session, alice, user_id=bob.id)

    def test_admin_can_view_any_user_events(self, session):
        admin = _make_user(session, "Admin", role="admin")
        alice = _make_user(session, "Alice")
        bob = _make_user(session, "Bob")
        _make_team_with_members(session, "Team A", alice, bob)
        give_peer_kudos(session, alice, bob.id, "thanks bob")

        results = list_events(session, admin, user_id=bob.id)
        assert len(results) == 1


# ── detect_events ──


class FakeGitLabClient:
    def __init__(self, mrs=None, mr_detail=None, mr_notes=None, issues=None, commits_by_file=None):
        self._mrs = mrs or []
        self._mr_detail = mr_detail or {}
        self._mr_notes = mr_notes or {}
        self._issues = issues or []
        self._commits_by_file = commits_by_file or {}

    def _get(self, endpoint, params=None):
        if "/merge_requests/" in endpoint:
            iid = int(endpoint.rsplit("/", 1)[-1])
            return self._mr_detail.get(iid, {})
        return {}

    def _get_paginated(self, endpoint, params=None, per_page=50, max_pages=10):
        if endpoint.endswith("/merge_requests"):
            return self._mrs
        if endpoint.endswith("/issues"):
            return self._issues
        if "/merge_requests/" in endpoint and endpoint.endswith("/notes"):
            iid = int(endpoint.split("/merge_requests/")[1].split("/")[0])
            return self._mr_notes.get(iid, [])
        if endpoint.endswith("/repository/commits"):
            filename = (params or {}).get("path")
            return self._commits_by_file.get(filename, [])
        return []


class TestDetectEvents:
    def test_intern_cannot_trigger_detection(self, session):
        alice = _make_user(session, "Alice", gitlab_username="alice_gl")
        with pytest.raises(ForbiddenError):
            detect_events(session, FakeGitLabClient(), alice, project_ids=[1])

    def test_mr_comment_creates_event_with_resolved_recipient(self, session):
        admin = _make_user(session, "Admin", role="admin")
        helper = _make_user(session, "Helper", gitlab_username="helper_gl")
        _make_user(session, "Recipient", gitlab_username="recipient_gl")

        client = FakeGitLabClient(
            mrs=[{"iid": 5}],
            mr_detail={5: {"iid": 5, "author": {"id": 999}}},
            mr_notes={
                5: [
                    {
                        "id": 1,
                        "system": False,
                        "author": {"id": 111, "username": "helper_gl"},
                        "body": "you should check with @recipient_gl on this",
                        "created_at": "2026-06-01T10:00:00Z",
                    }
                ]
            },
        )
        result = detect_events(session, client, admin, project_ids=[42])
        assert result["created"] == 1

        events = list_events(session, admin, user_id=helper.id)
        assert len(events) == 1
        assert events[0]["source_type"] == "mr_comment"
        assert events[0]["recipient_name"] == "Recipient"

    def test_detection_is_idempotent(self, session):
        admin = _make_user(session, "Admin", role="admin")
        _make_user(session, "Helper", gitlab_username="helper_gl")

        client = FakeGitLabClient(
            mrs=[{"iid": 5}],
            mr_detail={5: {"iid": 5, "author": {"id": 999}}},
            mr_notes={
                5: [
                    {
                        "id": 1,
                        "system": False,
                        "author": {"id": 111, "username": "helper_gl"},
                        "body": "no mentions here",
                        "created_at": "2026-06-01T10:00:00Z",
                    }
                ]
            },
        )
        first = detect_events(session, client, admin, project_ids=[42])
        second = detect_events(session, client, admin, project_ids=[42])
        assert first["created"] == 1
        assert second["created"] == 0

    def test_untracked_commenter_produces_no_event(self, session):
        admin = _make_user(session, "Admin", role="admin")
        client = FakeGitLabClient(
            mrs=[{"iid": 5}],
            mr_detail={5: {"iid": 5, "author": {"id": 999}}},
            mr_notes={
                5: [
                    {
                        "id": 1,
                        "system": False,
                        "author": {"id": 111, "username": "not_a_tracked_user"},
                        "body": "hi",
                        "created_at": "2026-06-01T10:00:00Z",
                    }
                ]
            },
        )
        result = detect_events(session, client, admin, project_ids=[42])
        assert result["created"] == 0

    def test_shared_doc_edit_matched_by_email(self, session):
        admin = _make_user(session, "Admin", role="admin")
        helper = _make_user(session, "Helper", gitlab_username="helper_gl", global_email="helper@example.com")

        client = FakeGitLabClient(
            commits_by_file={
                "README.md": [
                    {
                        "id": "abc123",
                        "author_name": "Helper Person",
                        "author_email": "helper@example.com",
                        "created_at": "2026-06-01T10:00:00Z",
                    }
                ]
            }
        )
        result = detect_events(session, client, admin, project_ids=[42])
        assert result["created"] == 1

        events = list_events(session, admin, user_id=helper.id)
        assert events[0]["source_type"] == "shared_doc_edit"
