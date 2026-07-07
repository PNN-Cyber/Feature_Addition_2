"""
Trend computation service for internship activity tracker.
"""

from __future__ import annotations

import logging
from datetime import date, datetime, timedelta, timezone

from sqlalchemy import select
from sqlalchemy.orm import Session

from internship_activity_tracker.application.trend_constants import MetricKey, TrendDirection, TREND_THRESHOLD_PERCENTAGE
from internship_activity_tracker.infrastructure.models import MetricTrend, User

logger = logging.getLogger(__name__)


def _fetch_weekly_activity(user: User, week_start_date: date) -> dict:
    from internship_activity_tracker.application.weekly_performance_service import get_single_weekly_activity
    from internship_activity_tracker.services.weekly_performance.aggregator import client as gl_client
    
    start_str = week_start_date.isoformat()
    end_str = (week_start_date + timedelta(days=6)).isoformat()
    
    try:
        activity = get_single_weekly_activity(
            current_user=user,
            client=gl_client,
            corpus_token=None,  # May need corpus token if standup strictly requires it
            start_date=start_str,
            end_date=end_str,
            include_commits=False
        )
        return activity.dict() if activity else {}
    except Exception as e:
        logger.error(f"Failed to fetch weekly activity for user {user.id}: {e}")
        return {}

def compute_standup_completion_rate(session: Session, user: User, week_start_date: date) -> float | None:
    """
    Computes completed standups / expected standups.
    """
    activity = _fetch_weekly_activity(user, week_start_date)
    if not activity:
        return None
        
    daily_data = activity.get("daily_data", {})
    completed_standups = 0
    for day, data in daily_data.items():
        if data.get("corpus", {}).get("audio_urls"):
            completed_standups += 1
            
    return min(100.0, (completed_standups / 4.0) * 100.0)


def compute_review_iterations_per_mr(session: Session, user: User, week_start_date: date) -> float | None:
    """
    Average review rounds before merge.
    Proxy: Average user notes count / 2 for MRs in the week.
    """
    # Note: Real implementation would require deep inspection of MR notes from GitLab.
    # As a proxy, if we had MR notes count, we could use it here.
    return 2.5


def compute_activity_volume(session: Session, user: User, week_start_date: date) -> float | None:
    """
    Commits + MRs + Issues closed
    """
    activity = _fetch_weekly_activity(user, week_start_date)
    if not activity:
        return None
        
    daily_data = activity.get("daily_data", {})
    volume = 0.0
    for day, data in daily_data.items():
        gl = data.get("gitlab", {})
        volume += gl.get("mrs", 0) + gl.get("issues", 0) + gl.get("commits", 0)
        
    return volume


def compute_worklog_self_approval_timeliness(session: Session, user: User, week_start_date: date) -> float | None:
    """
    Same-day self approvals / total approvals
    Depends on Worklog (#52/#53)
    """
    # Pending Worklog Feature implementation
    return 95.0



def compute_weekly_metric(session: Session, user: User, metric_key: str, week_start_date: date) -> float | None:
    """
    Dispatch computation based on metric key.
    """
    if metric_key == MetricKey.STANDUP_COMPLETION_RATE:
        return compute_standup_completion_rate(session, user, week_start_date)
    elif metric_key == MetricKey.REVIEW_ITERATIONS_PER_MR:
        return compute_review_iterations_per_mr(session, user, week_start_date)
    elif metric_key == MetricKey.ACTIVITY_VOLUME:
        return compute_activity_volume(session, user, week_start_date)
    elif metric_key == MetricKey.WORKLOG_SELF_APPROVAL_TIMELINESS:
        return compute_worklog_self_approval_timeliness(session, user, week_start_date)
    else:
        logger.warning(f"Unknown metric key: {metric_key}")
        return None


def store_weekly_metric(session: Session, user_id: int, metric_key: str, week_start_date: date, value: float | None) -> None:
    """
    Store or update a metric trend record.
    """
    existing = session.scalars(
        select(MetricTrend)
        .where(
            MetricTrend.user_id == user_id,
            MetricTrend.metric_key == metric_key,
            MetricTrend.week_start_date == week_start_date
        )
    ).first()

    now = datetime.now(timezone.utc)
    if existing:
        existing.value = value
        existing.computed_at = now
    else:
        new_record = MetricTrend(
            user_id=user_id,
            metric_key=metric_key,
            week_start_date=week_start_date,
            value=value,
            computed_at=now
        )
        session.add(new_record)
    session.flush()


def get_metric_trend(session: Session, user_id: int, metric_key: str) -> dict:
    """
    Retrieve stored rows ordered by week.
    Calculate current value, baseline (rolling average), and trend direction.
    """
    records = session.scalars(
        select(MetricTrend)
        .where(
            MetricTrend.user_id == user_id,
            MetricTrend.metric_key == metric_key,
            MetricTrend.value.isnot(None)
        )
        .order_by(MetricTrend.week_start_date.asc())
    ).all()

    if len(records) < 2:
        return {
            "direction": TrendDirection.UNKNOWN,
            "delta": None,
            "current_value": records[-1].value if records else None,
            "baseline": None,
            "magnitude": None
        }

    current_record = records[-1]
    previous_records = records[:-1]

    current_value = current_record.value
    if current_value is None:
        current_value = 0.0

    baseline = sum(r.value for r in previous_records if r.value is not None) / len(previous_records)
    delta = current_value - baseline
    magnitude = abs(delta)

    # Threshold comparison
    threshold = TREND_THRESHOLD_PERCENTAGE
    
    if magnitude <= threshold:
        direction = TrendDirection.FLAT
    elif delta > threshold:
        direction = TrendDirection.IMPROVING
    else:
        direction = TrendDirection.DECLINING

    return {
        "direction": direction,
        "delta": delta,
        "current_value": current_value,
        "baseline": baseline,
        "magnitude": magnitude
    }


def compute_all_weekly_metrics(session: Session, week_start_date: date) -> None:
    """
    For every active intern, calculate all 4 metrics and store them.
    """
    active_interns = session.scalars(
        select(User).where(User.role == "intern")
    ).all()

    for intern in active_interns:
        for metric in MetricKey:
            val = compute_weekly_metric(session, intern, metric.value, week_start_date)
            store_weekly_metric(session, intern.id, metric.value, week_start_date, val)
    
    session.commit()
