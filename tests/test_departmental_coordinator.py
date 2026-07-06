"""Tests for the DepartmentalCoordinator service.

DB-dependent tests are gated via conftest.py and require DATABASE_URL to be
set to a live PostgreSQL instance.  Pure-logic tests run without any DB.
"""

from __future__ import annotations

from unittest.mock import MagicMock, patch

import pytest

from internship_activity_tracker.application.exceptions import ConflictError, ForbiddenError, NotFoundError

# ── Helpers ───────────────────────────────────────────────────────────────────


def _make_user(role: str = "admin", user_id: int = 1, batch_id: int | None = None) -> MagicMock:
    u = MagicMock()
    u.id = user_id
    u.role = role
    u.name = f"User{user_id}"
    u.corpus_username = f"user{user_id}"
    u.batch_id = batch_id
    return u


def _make_batch(batch_id: int = 10) -> MagicMock:
    b = MagicMock()
    b.id = batch_id
    b.name = f"Batch{batch_id}"
    return b


def _make_dc(user_id: int = 2, batch_id: int = 10, revoked: bool = False) -> MagicMock:
    dc = MagicMock()
    dc.id = 99
    dc.user_id = user_id
    dc.batch_id = batch_id
    dc.assigned_by = 1
    dc.assigned_at = MagicMock()
    dc.assigned_at.isoformat.return_value = "2026-01-01T00:00:00"
    dc.revoked_at = MagicMock() if revoked else None
    if revoked:
        dc.revoked_at.isoformat.return_value = "2026-06-01T00:00:00"  # pyrefly: ignore [missing-attribute]
    dc.user = _make_user(role="mentor", user_id=user_id)
    dc.batch = _make_batch(batch_id)
    dc.assigner = _make_user(role="admin", user_id=1)
    return dc


# ── Unit tests (no DB) ────────────────────────────────────────────────────────


class TestDesignateValidations:
    """Service-level validation without hitting the database."""

    def _call(self, session: MagicMock, actor_role: str = "admin", target_role: str = "mentor"):
        from internship_activity_tracker.application import departmental_coordinator_service as svc

        actor = _make_user(role=actor_role, user_id=1)
        batch = _make_batch(batch_id=10)
        target = _make_user(role=target_role, user_id=2)

        session.get.side_effect = lambda model, pk: batch if pk == 10 else target
        session.scalar.return_value = None  # no existing record

        return svc, actor, session

    def test_non_admin_actor_raises_forbidden(self):
        session = MagicMock()
        svc, actor, session = self._call(session, actor_role="mentor")
        with pytest.raises(ForbiddenError):
            svc.designate_departmental_coordinator(session, actor, batch_id=10, user_id=2)

    def test_non_mentor_target_raises_forbidden(self):
        from internship_activity_tracker.application import departmental_coordinator_service as svc

        actor = _make_user(role="admin", user_id=1)
        batch = _make_batch(batch_id=10)
        target = _make_user(role="intern", user_id=2)

        session = MagicMock()
        session.get.side_effect = lambda model, pk: batch if pk == 10 else target
        session.scalar.return_value = None

        with pytest.raises(ForbiddenError, match="Only faculty"):
            svc.designate_departmental_coordinator(session, actor, batch_id=10, user_id=2)

    def test_missing_batch_raises_not_found(self):
        from internship_activity_tracker.application import departmental_coordinator_service as svc

        actor = _make_user(role="admin")
        session = MagicMock()
        session.get.return_value = None  # batch not found

        with pytest.raises(NotFoundError, match="Batch"):
            svc.designate_departmental_coordinator(session, actor, batch_id=999, user_id=2)

    def test_missing_user_raises_not_found(self):
        from internship_activity_tracker.application import departmental_coordinator_service as svc

        actor = _make_user(role="admin")
        batch = _make_batch(batch_id=10)

        session = MagicMock()
        # First call (batch) succeeds; second call (user) returns None
        session.get.side_effect = [batch, None]

        with pytest.raises(NotFoundError, match="User"):
            svc.designate_departmental_coordinator(session, actor, batch_id=10, user_id=999)

    def test_active_designation_raises_conflict(self):
        from internship_activity_tracker.application import departmental_coordinator_service as svc

        actor = _make_user(role="admin", user_id=1)
        batch = _make_batch(batch_id=10)
        target = _make_user(role="mentor", user_id=2)
        existing_dc = _make_dc(user_id=2, batch_id=10, revoked=False)

        session = MagicMock()
        session.get.side_effect = lambda model, pk: batch if pk == 10 else target
        session.scalar.return_value = existing_dc

        with pytest.raises(ConflictError, match="already an active"):
            svc.designate_departmental_coordinator(session, actor, batch_id=10, user_id=2)


class TestRevokeValidations:
    def test_revoke_non_existent_raises_not_found(self):
        from internship_activity_tracker.application import departmental_coordinator_service as svc

        actor = _make_user(role="admin")
        session = MagicMock()
        session.scalar.return_value = None

        with pytest.raises(NotFoundError):
            svc.revoke_departmental_coordinator(session, actor, batch_id=10, user_id=2)

    def test_non_admin_revoke_raises_forbidden(self):
        from internship_activity_tracker.application import departmental_coordinator_service as svc

        actor = _make_user(role="mentor")
        session = MagicMock()

        with pytest.raises(ForbiddenError):
            svc.revoke_departmental_coordinator(session, actor, batch_id=10, user_id=2)


class TestListAccess:
    def test_unrelated_intern_raises_forbidden(self):
        from internship_activity_tracker.application import departmental_coordinator_service as svc

        actor = _make_user(role="intern", user_id=5, batch_id=99)  # different batch
        session = MagicMock()
        # can_access_batch returns False for interns in wrong batch
        with patch(
            "internship_activity_tracker.application.departmental_coordinator_service.can_access_batch",
            return_value=False,
        ):
            with pytest.raises(ForbiddenError):
                svc.list_departmental_coordinators(session, actor, batch_id=10)

    def test_admin_can_always_list(self):
        from internship_activity_tracker.application import departmental_coordinator_service as svc

        actor = _make_user(role="admin")
        session = MagicMock()
        session.scalars.return_value.all.return_value = []

        with patch(
            "internship_activity_tracker.application.departmental_coordinator_service.can_access_batch",
            return_value=True,
        ):
            result = svc.list_departmental_coordinators(session, actor, batch_id=10)
        assert result == []
