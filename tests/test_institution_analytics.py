from __future__ import annotations

import os
from unittest.mock import patch

import pytest
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

from internship_activity_tracker.application.exceptions import ForbiddenError
from internship_activity_tracker.application.institution_analytics_service import (
    get_institution_analytics,
    get_institution_drilldown,
)
from internship_activity_tracker.infrastructure.database import Base
from internship_activity_tracker.infrastructure.models import Batch, User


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
    u = User(name=name, corpus_username=name.lower(), role=role, **kw)
    session.add(u)
    session.flush()
    return u


def test_require_mentor_or_admin_role(session):
    intern = _make_user(session, "Intern", "intern")
    with pytest.raises(ForbiddenError, match="You do not have permission to perform this action."):
        get_institution_analytics(session, intern, "token")

    with pytest.raises(ForbiddenError, match="You do not have permission to perform this action."):
        get_institution_drilldown(session, intern, "token", "Swecha")


@patch("internship_activity_tracker.application.standup_service.get_standup_analytics")
def test_get_institution_analytics(mock_get_analytics, session):
    admin = _make_user(session, "Admin", "admin")
    batch = Batch(name="Batch 1", start_date="2026-01-01", end_date="2026-12-31")
    session.add(batch)
    session.flush()

    _make_user(session, "Intern1", "intern", institution_name="Swecha", batch_id=batch.id)
    _make_user(session, "Intern2", "intern", institution_name="Swecha", batch_id=batch.id)
    _make_user(session, "Intern3", "intern", institution_name="Other", batch_id=batch.id)
    _make_user(session, "Intern4", "intern", institution_name="", batch_id=batch.id)  # maps to Unknown

    mock_get_analytics.return_value = {
        "interns": [
            {
                "intern_id": "intern1",
                "score": 100,
                "upload_count": 5,
                "daily_totals": {"2026-07-06": 1, "2026-07-05": 1},
            },
            {
                "intern_id": "intern2",
                "score": 50,
                "upload_count": 1,
                "daily_totals": {"2026-07-06": 1},
            },
            {
                "intern_id": "intern3",
                "score": 80,
                "upload_count": 2,
                "daily_totals": {"2026-07-06": 1},
            },
            {
                "intern_id": "intern4",
                "score": 20,
                "upload_count": 0,
                "daily_totals": {},
            },
        ]
    }

    res = get_institution_analytics(session, admin, "token", batch_id=batch.id, window_days=2)
    institutions = res["institutions"]

    # We expect 3 groups: Swecha (2 interns), Other (1 intern), Unknown (1 intern)
    assert len(institutions) == 3

    swecha = next(i for i in institutions if i["institution_name"] == "Swecha")
    assert swecha["intern_count"] == 2
    assert swecha["avg_score"] == 75.0  # (100 + 50) / 2
    assert swecha["avg_audio_contributions"] == 3.0  # (5 + 1) / 2
    assert swecha["avg_standup_rate"] == 0.75  # (1.0 + 0.5) / 2

    other = next(i for i in institutions if i["institution_name"] == "Other")
    assert other["intern_count"] == 1
    assert other["avg_score"] == 80.0
    assert other["avg_audio_contributions"] == 2.0
    assert other["avg_standup_rate"] == 0.5

    unknown = next(i for i in institutions if i["institution_name"] == "Unknown")
    assert unknown["intern_count"] == 1
    assert unknown["avg_score"] == 20.0
    assert unknown["avg_audio_contributions"] == 0.0
    assert unknown["avg_standup_rate"] == 0.0


@patch("internship_activity_tracker.application.standup_service.get_standup_analytics")
def test_get_institution_drilldown(mock_get_analytics, session):
    admin = _make_user(session, "Admin", "admin")
    batch = Batch(name="Batch 1", start_date="2026-01-01", end_date="2026-12-31")
    session.add(batch)
    session.flush()

    _make_user(session, "Intern1", "intern", institution_name="Swecha", batch_id=batch.id)
    _make_user(session, "Intern2", "intern", institution_name="Swecha", batch_id=batch.id)
    _make_user(session, "Intern3", "intern", institution_name="Other", batch_id=batch.id)

    mock_get_analytics.return_value = {
        "interns": [
            {
                "intern_id": "intern1",
                "score": 100,
                "upload_count": 5,
                "daily_totals": {"2026-07-06": 1, "2026-07-05": 1},
            },
            {
                "intern_id": "intern2",
                "score": 50,
                "upload_count": 1,
                "daily_totals": {"2026-07-06": 1},
            },
        ]
    }

    res = get_institution_drilldown(session, admin, "token", "Swecha", batch_id=batch.id, window_days=2)
    assert res["institution_name"] == "Swecha"
    interns = res["interns"]
    assert len(interns) == 2
    assert {i["name"] for i in interns} == {"Intern1", "Intern2"}
