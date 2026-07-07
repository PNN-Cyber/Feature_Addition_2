from __future__ import annotations

import os
from datetime import date
from unittest.mock import MagicMock, patch

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

from app.dependencies import (  # pyrefly: ignore [missing-import]
    get_corpus_token,
    get_current_user,
    get_db,
    get_gitlab_client,
)
from app.main import app  # pyrefly: ignore [missing-import]
from internship_activity_tracker.infrastructure.database import Base
from internship_activity_tracker.infrastructure.models import (
    Batch,
    CorroborationFlag,
    MentorBatch,
    User,
)
from internship_activity_tracker.services.weekly_performance.models import WeeklyActivity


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
def client(session):
    # Override get_db to return our test session
    app.dependency_overrides[get_db] = lambda: session
    c = TestClient(app)
    yield c
    app.dependency_overrides.clear()


def _make_batch(session, name: str = "Summer 2026") -> Batch:
    b = Batch(name=name)
    session.add(b)
    session.flush()
    return b


def _make_user(
    session,
    id: int,
    username: str,
    role: str = "intern",
    name: str = "User",
    batch_id: int | None = None,
) -> User:
    u = User(
        id=id,
        name=name,
        corpus_username=username,
        gitlab_username=f"{username}_git",
        role=role,
        batch_id=batch_id,
    )
    session.add(u)
    session.flush()
    return u


def _assign_mentor(session, mentor_id: int, batch_id: int) -> MentorBatch:
    mb = MentorBatch(mentor_id=mentor_id, batch_id=batch_id)
    session.add(mb)
    session.flush()
    return mb


# ── Tests ────────────────────────────────────────────────────────────────────


@patch("internship_activity_tracker.application.corroboration_service.verify_user_standup")
@patch("internship_activity_tracker.application.corroboration_service.aggregate_intern_data")
def test_run_check_success_and_no_activity(
    mock_agg,
    mock_verify,
    client,
    session,
) -> None:
    batch = _make_batch(session)
    intern = _make_user(session, 1, "intern1", role="intern", batch_id=batch.id)
    mentor = _make_user(session, 2, "mentor1", role="mentor")
    _assign_mentor(session, mentor.id, batch.id)

    # Mock standup submitted (status = COMPLETED)
    mock_verify.return_value = {
        "status": "COMPLETED",
        "valid_count": 1,
    }

    # Mock zero gitlab activity
    activity = WeeklyActivity(
        intern_name=intern.name,
        gitlab_username=intern.gitlab_username or "",
        corpus_uid=intern.corpus_username,
    )
    activity.daily_data = {
        "2026-10-29": {
            "gitlab": {
                "commits": 0,
                "mrs": 0,
                "issues": 0,
                "time_spent_seconds": 0,
                "mrs_open_time": 0,
                "mrs_merged_time": 0,
                "issues_open_time": 0,
                "issues_closed_time": 0,
                "active_hours": [],
                "events_by_hour": {},
            },
            "corpus": {"audio_urls": []},
        }
    }
    mock_agg.return_value = activity

    # Configure overrides
    app.dependency_overrides[get_current_user] = lambda: mentor
    app.dependency_overrides[get_corpus_token] = lambda: "token"
    app.dependency_overrides[get_gitlab_client] = lambda: MagicMock()

    payload = {"user_id": intern.id, "check_date": "2026-10-29"}
    response = client.post("/api/corroboration/check", json=payload)
    assert response.status_code == 200
    res_data = response.json()
    assert res_data["user_id"] == intern.id
    assert res_data["check_type"] == "standup_without_activity"
    assert res_data["related_parameter_key"] == "uses_time_effectively"
    assert res_data["resolved"] is False

    # Check DB
    db_flag = session.query(CorroborationFlag).first()
    assert db_flag is not None
    assert db_flag.user_id == intern.id
    assert db_flag.resolved is False


@patch("internship_activity_tracker.application.corroboration_service.verify_user_standup")
@patch("internship_activity_tracker.application.corroboration_service.aggregate_intern_data")
def test_run_check_with_activity_creates_no_flag(
    mock_agg,
    mock_verify,
    client,
    session,
) -> None:
    batch = _make_batch(session)
    intern = _make_user(session, 1, "intern1", role="intern", batch_id=batch.id)
    mentor = _make_user(session, 2, "mentor1", role="mentor")
    _assign_mentor(session, mentor.id, batch.id)

    # Mock standup submitted (status = COMPLETED)
    mock_verify.return_value = {
        "status": "COMPLETED",
        "valid_count": 1,
    }

    # Mock gitlab activity exists
    activity = WeeklyActivity(
        intern_name=intern.name,
        gitlab_username=intern.gitlab_username or "",
        corpus_uid=intern.corpus_username,
    )
    activity.daily_data = {
        "2026-10-29": {
            "gitlab": {
                "commits": 2,
                "mrs": 0,
                "issues": 0,
                "time_spent_seconds": 0,
                "mrs_open_time": 0,
                "mrs_merged_time": 0,
                "issues_open_time": 0,
                "issues_closed_time": 0,
                "active_hours": [],
                "events_by_hour": {},
            },
            "corpus": {"audio_urls": []},
        }
    }
    mock_agg.return_value = activity

    app.dependency_overrides[get_current_user] = lambda: mentor
    app.dependency_overrides[get_corpus_token] = lambda: "token"
    app.dependency_overrides[get_gitlab_client] = lambda: MagicMock()

    payload = {"user_id": intern.id, "check_date": "2026-10-29"}
    response = client.post("/api/corroboration/check", json=payload)
    assert response.status_code == 200
    assert response.json() is None

    # Check DB
    assert session.query(CorroborationFlag).count() == 0


@patch("internship_activity_tracker.application.corroboration_service.verify_user_standup")
@patch("internship_activity_tracker.application.corroboration_service.aggregate_intern_data")
def test_run_check_no_standup_creates_no_flag(
    mock_agg,
    mock_verify,
    client,
    session,
) -> None:
    batch = _make_batch(session)
    intern = _make_user(session, 1, "intern1", role="intern", batch_id=batch.id)
    mentor = _make_user(session, 2, "mentor1", role="mentor")
    _assign_mentor(session, mentor.id, batch.id)

    # Mock standup missed (status = PENDING)
    mock_verify.return_value = {
        "status": "PENDING",
        "valid_count": 0,
    }

    app.dependency_overrides[get_current_user] = lambda: mentor
    app.dependency_overrides[get_corpus_token] = lambda: "token"
    app.dependency_overrides[get_gitlab_client] = lambda: MagicMock()

    payload = {"user_id": intern.id, "check_date": "2026-10-29"}
    response = client.post("/api/corroboration/check", json=payload)
    assert response.status_code == 200
    assert response.json() is None

    # Check DB
    assert session.query(CorroborationFlag).count() == 0


@patch("internship_activity_tracker.application.corroboration_service.verify_user_standup")
@patch("internship_activity_tracker.application.corroboration_service.aggregate_intern_data")
def test_run_check_upsert_prevention(
    mock_agg,
    mock_verify,
    client,
    session,
) -> None:
    batch = _make_batch(session)
    intern = _make_user(session, 1, "intern1", role="intern", batch_id=batch.id)
    mentor = _make_user(session, 2, "mentor1", role="mentor")
    _assign_mentor(session, mentor.id, batch.id)

    mock_verify.return_value = {"status": "COMPLETED", "valid_count": 1}
    activity = WeeklyActivity(
        intern_name=intern.name,
        gitlab_username=intern.gitlab_username or "",
        corpus_uid=intern.corpus_username,
    )
    activity.daily_data = {
        "2026-10-29": {
            "gitlab": {
                "commits": 0,
                "mrs": 0,
                "issues": 0,
                "time_spent_seconds": 0,
                "mrs_open_time": 0,
                "mrs_merged_time": 0,
                "issues_open_time": 0,
                "issues_closed_time": 0,
                "active_hours": [],
                "events_by_hour": {},
            },
            "corpus": {"audio_urls": []},
        }
    }
    mock_agg.return_value = activity

    app.dependency_overrides[get_current_user] = lambda: mentor
    app.dependency_overrides[get_corpus_token] = lambda: "token"
    app.dependency_overrides[get_gitlab_client] = lambda: MagicMock()

    payload = {"user_id": intern.id, "check_date": "2026-10-29"}
    r1 = client.post("/api/corroboration/check", json=payload)
    assert r1.status_code == 200

    r2 = client.post("/api/corroboration/check", json=payload)
    assert r2.status_code == 200

    # There should only be 1 flag row in the DB
    assert session.query(CorroborationFlag).count() == 1


def test_get_flags_scoped_access(client, session) -> None:
    batch_a = _make_batch(session, "Batch A")
    batch_b = _make_batch(session, "Batch B")

    intern_a = _make_user(session, 1, "internA", role="intern", batch_id=batch_a.id)
    intern_b = _make_user(session, 2, "internB", role="intern", batch_id=batch_b.id)

    mentor_a = _make_user(session, 3, "mentorA", role="mentor")
    _assign_mentor(session, mentor_a.id, batch_a.id)

    admin = _make_user(session, 4, "admin1", role="admin")

    flag_a = CorroborationFlag(
        user_id=intern_a.id,
        check_type="standup_without_activity",
        related_parameter_key="uses_time_effectively",
        flagged_date=date(2026, 10, 29),
    )
    flag_b = CorroborationFlag(
        user_id=intern_b.id,
        check_type="standup_without_activity",
        related_parameter_key="uses_time_effectively",
        flagged_date=date(2026, 10, 29),
    )
    session.add_all([flag_a, flag_b])
    session.flush()

    # 1. Mentor A views -> should only see flag_a
    app.dependency_overrides[get_current_user] = lambda: mentor_a
    resp = client.get("/api/corroboration/flags")
    assert resp.status_code == 200
    res_data = resp.json()
    assert len(res_data) == 1
    assert res_data[0]["user_id"] == intern_a.id

    # 2. Admin views -> should see both
    app.dependency_overrides[get_current_user] = lambda: admin
    resp = client.get("/api/corroboration/flags")
    assert resp.status_code == 200
    assert len(resp.json()) == 2

    # 3. Intern views -> should get 403 Forbidden
    app.dependency_overrides[get_current_user] = lambda: intern_a
    resp = client.get("/api/corroboration/flags")
    assert resp.status_code == 403


def test_resolve_flag_scenarios(client, session) -> None:
    batch_a = _make_batch(session, "Batch A")
    batch_b = _make_batch(session, "Batch B")

    intern_a = _make_user(session, 1, "internA", role="intern", batch_id=batch_a.id)
    intern_b = _make_user(session, 2, "internB", role="intern", batch_id=batch_b.id)

    mentor_a = _make_user(session, 3, "mentorA", role="mentor")
    _assign_mentor(session, mentor_a.id, batch_a.id)

    flag_a = CorroborationFlag(
        user_id=intern_a.id,
        check_type="standup_without_activity",
        related_parameter_key="uses_time_effectively",
        flagged_date=date(2026, 10, 29),
    )
    flag_b = CorroborationFlag(
        user_id=intern_b.id,
        check_type="standup_without_activity",
        related_parameter_key="uses_time_effectively",
        flagged_date=date(2026, 10, 29),
    )
    session.add_all([flag_a, flag_b])
    session.flush()

    # 1. Mentor A tries to resolve flag_b (out of scope) -> 403 Forbidden
    app.dependency_overrides[get_current_user] = lambda: mentor_a
    payload = {"note": "Valid reason for batch B flag"}
    resp = client.post(f"/api/corroboration/flags/{flag_b.id}/resolve", json=payload)
    assert resp.status_code == 403

    # 2. Mentor A resolves flag_a (in scope) -> 200 OK
    payload = {"note": "Approved due to local electricity issue"}
    resp = client.post(f"/api/corroboration/flags/{flag_a.id}/resolve", json=payload)
    assert resp.status_code == 200
    res_data = resp.json()
    assert res_data["resolved"] is True
    assert res_data["resolution_note"] == "Approved due to local electricity issue"
    assert res_data["resolved_by"] == mentor_a.id

    app.dependency_overrides[get_current_user] = lambda: intern_a
    resp = client.post(f"/api/corroboration/flags/{flag_a.id}/resolve", json=payload)
    assert resp.status_code == 403


def test_create_flag_invalid_check_type_rejection(session) -> None:
    from internship_activity_tracker.application.corroboration_service import create_corroboration_flag
    from internship_activity_tracker.application.exceptions import AppError

    batch = _make_batch(session)
    intern = _make_user(session, 1, "intern1", role="intern", batch_id=batch.id)

    with pytest.raises(AppError) as exc_info:
        create_corroboration_flag(
            session=session,
            user_id=intern.id,
            check_type="invalid_check_type",
            related_parameter_key="uses_time_effectively",
            flagged_date=date(2026, 10, 29),
        )
    assert exc_info.value.status_code == 400
    assert "Invalid check_type" in exc_info.value.message

    with pytest.raises(AppError) as exc_info:
        create_corroboration_flag(
            session=session,
            user_id=intern.id,
            check_type="standup_without_activity",
            related_parameter_key="invalid_parameter_key",
            flagged_date=date(2026, 10, 29),
        )
    assert exc_info.value.status_code == 400
    assert "Invalid related_parameter_key" in exc_info.value.message


@patch("internship_activity_tracker.application.corroboration_service.verify_user_standup")
@patch("internship_activity_tracker.application.corroboration_service.aggregate_intern_data")
def test_activity_without_standup_scenarios(
    mock_agg,
    mock_verify,
    client,
    session,
) -> None:
    batch = _make_batch(session)
    intern = _make_user(session, 1, "intern1", role="intern", batch_id=batch.id)
    mentor = _make_user(session, 2, "mentor1", role="mentor")
    _assign_mentor(session, mentor.id, batch.id)

    app.dependency_overrides[get_current_user] = lambda: mentor
    app.dependency_overrides[get_corpus_token] = lambda: "token"
    app.dependency_overrides[get_gitlab_client] = lambda: MagicMock()

    # Mock GitLab activity (commits > 0)
    activity = WeeklyActivity(
        intern_name=intern.name,
        gitlab_username=intern.gitlab_username or "",
        corpus_uid=intern.corpus_username,
    )
    activity.daily_data = {
        "2026-10-29": {
            "gitlab": {
                "commits": 3,
                "mrs": 0,
                "issues": 0,
                "time_spent_seconds": 0,
                "mrs_open_time": 0,
                "mrs_merged_time": 0,
                "issues_open_time": 0,
                "issues_closed_time": 0,
                "active_hours": [],
                "events_by_hour": {},
            },
            "corpus": {"audio_urls": []},
        }
    }
    mock_agg.return_value = activity

    # Case 1: GitLab activity + NO standup -> flag created
    mock_verify.return_value = {
        "status": "PENDING",
        "valid_count": 0,
    }

    payload = {
        "user_id": intern.id,
        "check_date": "2026-10-29",
        "check_type": "activity_without_standup",
    }
    response = client.post("/api/corroboration/check", json=payload)
    assert response.status_code == 200
    res_data = response.json()
    assert res_data is not None
    assert res_data["user_id"] == intern.id
    assert res_data["check_type"] == "activity_without_standup"
    assert res_data["related_parameter_key"] == "is_punctual"
    assert res_data["resolved"] is False

    # Case 4: Rerun check (Idempotency) -> returns existing flag, does not duplicate in DB
    response_rerun = client.post("/api/corroboration/check", json=payload)
    assert response_rerun.status_code == 200
    assert response_rerun.json()["id"] == res_data["id"]

    db_flags = session.query(CorroborationFlag).all()
    assert len(db_flags) == 1

    # Case 2: GitLab activity + standup at >= 1 slot -> NO flag created
    # Remove existing flag from DB first to clean environment
    session.delete(db_flags[0])
    session.commit()

    mock_verify.return_value = {
        "status": "COMPLETED",
        "valid_count": 1,
    }
    response_with_standup = client.post("/api/corroboration/check", json=payload)
    assert response_with_standup.status_code == 200
    assert response_with_standup.json() is None
    assert session.query(CorroborationFlag).count() == 0

    # Case 3: NO activity -> NO flag created (even if standup is missing)
    activity_none = WeeklyActivity(
        intern_name=intern.name,
        gitlab_username=intern.gitlab_username or "",
        corpus_uid=intern.corpus_username,
    )
    activity_none.daily_data = {
        "2026-10-29": {
            "gitlab": {
                "commits": 0,
                "mrs": 0,
                "issues": 0,
                "time_spent_seconds": 0,
                "mrs_open_time": 0,
                "mrs_merged_time": 0,
                "issues_open_time": 0,
                "issues_closed_time": 0,
                "active_hours": [],
                "events_by_hour": {},
            },
            "corpus": {"audio_urls": []},
        }
    }
    mock_agg.return_value = activity_none
    mock_verify.return_value = {
        "status": "PENDING",
        "valid_count": 0,
    }
    response_no_activity = client.post("/api/corroboration/check", json=payload)
    assert response_no_activity.status_code == 200
    assert response_no_activity.json() is None
    assert session.query(CorroborationFlag).count() == 0

    # Case 5: Dismiss endpoint accepts resolved + resolution_note for this check_type
    # Manually insert a flag first
    flag = CorroborationFlag(
        user_id=intern.id,
        check_type="activity_without_standup",
        related_parameter_key="is_punctual",
        flagged_date=date(2026, 10, 29),
    )
    session.add(flag)
    session.commit()

    resolve_payload = {"note": "Resolved because intern had permission to skip standup"}
    response_resolve = client.post(f"/api/corroboration/flags/{flag.id}/resolve", json=resolve_payload)
    assert response_resolve.status_code == 200
    res_resolved = response_resolve.json()
    assert res_resolved["resolved"] is True
    assert res_resolved["resolution_note"] == "Resolved because intern had permission to skip standup"
    assert res_resolved["resolved_by"] == mentor.id
