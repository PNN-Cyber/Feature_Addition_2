from __future__ import annotations

import csv
import io

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from app.dependencies import get_current_user, get_db  # pyrefly: ignore [missing-import]
from app.main import app  # pyrefly: ignore [missing-import]
from internship_activity_tracker.infrastructure.database import Base
from internship_activity_tracker.infrastructure.models import Batch, MentorBatch, Team, User
from internship_activity_tracker.services.batch import export_service


@pytest.fixture()
def session():
    engine = create_engine(
        "sqlite://",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )
    Base.metadata.create_all(engine)
    factory = sessionmaker(bind=engine, expire_on_commit=False)
    db = factory()
    try:
        yield db
    finally:
        db.close()
        Base.metadata.drop_all(engine)
        engine.dispose()


@pytest.fixture()
def sample_data(session):
    batch = Batch(name="Summer 2026 / Batch A", date="2026-07-01")
    other_batch = Batch(name="Other Batch", date="2026-07-01")
    session.add_all([batch, other_batch])
    session.flush()

    team = Team(name="Team One", batch_id=batch.id, start_date="2026-07-01")
    session.add(team)
    session.flush()

    admin = User(name="Admin", corpus_username="admin", role="admin")
    mentor = User(name="Mentor", corpus_username="mentor", role="mentor")
    intern = User(
        name="Alice Example",
        corpus_username="alice",
        gitlab_username="alice_gl",
        role="intern",
        batch_id=batch.id,
        team_id=team.id,
    )
    inactive = User(
        name="No Activity",
        corpus_username="inactive",
        gitlab_username="inactive_gl",
        role="intern",
        batch_id=batch.id,
    )
    other = User(
        name="Other Intern",
        corpus_username="other",
        gitlab_username="other_gl",
        role="intern",
        batch_id=other_batch.id,
    )
    session.add_all([admin, mentor, intern, inactive, other])
    session.flush()
    session.add(MentorBatch(mentor_id=mentor.id, batch_id=batch.id))
    session.commit()
    return {
        "batch": batch,
        "team": team,
        "admin": admin,
        "mentor": mentor,
        "intern": intern,
        "inactive": inactive,
        "other": other,
    }


def _read_csv(text: str) -> list[dict[str, str]]:
    return list(csv.DictReader(io.StringIO(text)))


def test_successful_csv_export_headers_and_zero_activity_intern(session, sample_data):
    export = export_service.build_batch_performance_export(session, sample_data["admin"], sample_data["batch"].id)

    assert export.filename.startswith("Summer_2026_Batch_A_performance_")
    reader = csv.reader(io.StringIO(export.csv_content))
    assert next(reader) == export_service.PERFORMANCE_EXPORT_HEADERS

    rows = _read_csv(export.csv_content)
    assert [row["Corpus username"] for row in rows] == ["alice", "inactive"]
    inactive = rows[1]
    assert inactive["Total commits"] == "0"
    assert inactive["MRs opened"] == "0"
    assert inactive["Total time logged (hours)"] == "0"
    assert inactive["Leaderboard score"] == "0"


def test_numeric_values_export_without_units_or_percent_sign(session, sample_data, monkeypatch):
    def fake_metrics(db, intern_ids, *, start_date, end_date):
        assert sample_data["intern"].id in intern_ids
        return {
            sample_data["intern"].id: {
                "total_commits": 12,
                "mrs_opened": 3,
                "mrs_merged": 2,
                "issues_closed": 4,
                "total_corpus_audio_contributions": 5,
                "total_time_logged_hours": 7.5,
                "standup_submission_rate": 82.25,
                "average_mr_description_quality_score": 4.2,
                "leaderboard_score": 44,
            }
        }

    monkeypatch.setattr(export_service, "_load_performance_metrics", fake_metrics)

    export = export_service.build_batch_performance_export(session, sample_data["admin"], sample_data["batch"].id)
    rows = _read_csv(export.csv_content)
    alice = rows[0]

    assert alice["Total commits"] == "12"
    assert alice["MRs opened"] == "3"
    assert alice["Total time logged (hours)"] == "7.5"
    assert alice["Standup submission rate (%)"] == "82.25"
    assert alice["Average MR description quality score"] == "4.2"
    assert alice["Leaderboard score"] == "44"


def test_date_filter_passed_to_metric_loader(session, sample_data, monkeypatch):
    seen = {}

    def fake_metrics(db, intern_ids, *, start_date, end_date):
        seen["start_date"] = start_date.isoformat() if start_date else None
        seen["end_date"] = end_date.isoformat() if end_date else None
        return {}

    monkeypatch.setattr(export_service, "_load_performance_metrics", fake_metrics)

    export_service.build_batch_performance_export(
        session,
        sample_data["admin"],
        sample_data["batch"].id,
        start_date="2026-07-01",
        end_date="2026-07-15",
    )

    assert seen == {"start_date": "2026-07-01", "end_date": "2026-07-15"}


def test_export_endpoint_downloads_utf8_csv(session, sample_data):
    app.dependency_overrides[get_db] = lambda: session
    app.dependency_overrides[get_current_user] = lambda: sample_data["mentor"]
    client = TestClient(app)
    try:
        response = client.get(f"/api/batches/{sample_data['batch'].id}/performance/export.csv")
    finally:
        app.dependency_overrides.clear()

    assert response.status_code == 200
    assert response.headers["content-type"].startswith("text/csv")
    assert "charset=utf-8" in response.headers["content-type"]
    assert "attachment;" in response.headers["content-disposition"]
    assert "Summer_2026_Batch_A_performance_" in response.headers["content-disposition"]
    assert response.content.decode("utf-8").startswith("Name,Corpus username,GitLab username")


def test_unauthorized_intern_blocked(session, sample_data):
    app.dependency_overrides[get_db] = lambda: session
    app.dependency_overrides[get_current_user] = lambda: sample_data["intern"]
    client = TestClient(app)
    try:
        response = client.get(f"/api/batches/{sample_data['batch'].id}/performance/export.csv")
    finally:
        app.dependency_overrides.clear()

    assert response.status_code == 403
