"""
Tests for Trend Service
"""
import pytest
import os
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from internship_activity_tracker.infrastructure.database import Base
from datetime import date, timedelta
from internship_activity_tracker.application import trend_service
from internship_activity_tracker.application.trend_constants import MetricKey, TrendDirection
from internship_activity_tracker.infrastructure.models import MetricTrend, User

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

from internship_activity_tracker.application.trend_constants import MetricKey, TrendDirection
from internship_activity_tracker.infrastructure.models import MetricTrend, User

@pytest.fixture
def user(session):
    u = User(name="Test Intern", corpus_username="test", role="intern")
    session.add(u)
    session.flush()
    return u

def test_get_metric_trend_insufficient_history(session, user):
    trend = trend_service.get_metric_trend(session, user.id, MetricKey.ACTIVITY_VOLUME.value)
    assert trend["direction"] == TrendDirection.UNKNOWN
    assert trend["current_value"] is None

def test_store_and_compute_trend(session, user):
    week1 = date(2026, 7, 1)
    week2 = date(2026, 7, 8)
    week3 = date(2026, 7, 15)
    
    # Store history
    trend_service.store_weekly_metric(session, user.id, MetricKey.ACTIVITY_VOLUME.value, week1, 10.0)
    trend_service.store_weekly_metric(session, user.id, MetricKey.ACTIVITY_VOLUME.value, week2, 10.0)
    
    trend = trend_service.get_metric_trend(session, user.id, MetricKey.ACTIVITY_VOLUME.value)
    assert trend["direction"] == TrendDirection.FLAT
    assert trend["baseline"] == 10.0
    
    # Store an improving value
    trend_service.store_weekly_metric(session, user.id, MetricKey.ACTIVITY_VOLUME.value, week3, 20.0)
    trend = trend_service.get_metric_trend(session, user.id, MetricKey.ACTIVITY_VOLUME.value)
    assert trend["direction"] == TrendDirection.IMPROVING
    assert trend["current_value"] == 20.0
    assert trend["baseline"] == 10.0
    
    # Update to declining value
    trend_service.store_weekly_metric(session, user.id, MetricKey.ACTIVITY_VOLUME.value, week3, 2.0)
    trend = trend_service.get_metric_trend(session, user.id, MetricKey.ACTIVITY_VOLUME.value)
    assert trend["direction"] == TrendDirection.DECLINING
    assert trend["current_value"] == 2.0
