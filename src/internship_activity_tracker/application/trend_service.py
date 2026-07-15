import logging
from datetime import date, datetime, timedelta
from typing import Any, Dict

from sqlalchemy import select

from internship_activity_tracker.application.weekly_performance_service import get_batch_weekly_activity
from internship_activity_tracker.infrastructure.models import MetricTrend, User

logger = logging.getLogger(__name__)


def _calculate_standup_completion_rate(response) -> float:
    days_with_standup = sum(
        1
        for day_data in response.daily_data.values()
        if hasattr(day_data.corpus, "audio_urls") and day_data.corpus.audio_urls
    )
    return min(days_with_standup / 5.0, 1.0) * 100.0  # Percentage out of 5 expected days


def _calculate_activity_volume(response) -> float:
    volume = 0
    for day_data in response.daily_data.values():
        volume += day_data.gitlab.commits + day_data.gitlab.issues + day_data.gitlab.mrs
    return float(volume)


def _calculate_review_iterations_per_mr(response) -> float:
    # Placeholder: currently not exposed cleanly in WeeklyActivityResponse
    return 1.0


def _calculate_worklog_self_approval_timeliness(response) -> float:
    # Placeholder
    return 100.0


def compute_weekly_metrics_for_user(
    session, client, user: User, start_date: date, end_date: date, corpus_token: str | None = None
):
    # Re-use existing service
    responses = get_batch_weekly_activity(
        session,
        actor=None,
        client=client,
        interns=[user],
        start_date=start_date.isoformat(),
        end_date=end_date.isoformat(),
        allowed_usernames=None,
        corpus_token=corpus_token,
        include_commits=False,
    )

    if not responses:
        return

    resp = responses[0]

    metrics = {
        "standup_completion_rate": _calculate_standup_completion_rate(resp),
        "review_iterations_per_mr": _calculate_review_iterations_per_mr(resp),
        "activity_volume": _calculate_activity_volume(resp),
        "worklog_self_approval_timeliness": _calculate_worklog_self_approval_timeliness(resp),
    }

    now = datetime.utcnow()
    for key, value in metrics.items():
        stmt = select(MetricTrend).where(
            MetricTrend.user_id == user.id, MetricTrend.metric_key == key, MetricTrend.week_start_date == start_date
        )
        existing = session.execute(stmt).scalar_one_or_none()
        if existing:
            existing.value = value
            existing.computed_at = now
        else:
            trend = MetricTrend(
                user_id=user.id, metric_key=key, week_start_date=start_date, value=value, computed_at=now
            )
            session.add(trend)

    session.commit()


def compute_all_weekly_metrics(session, client, corpus_token: str | None = None):
    """
    Computes metrics for all interns incrementally for the past week.
    """
    today = date.today()
    # Find the start of the current week (e.g. Monday)
    start_of_week = today - timedelta(days=today.weekday())

    stmt = select(User).where(User.role == "intern")
    interns = session.execute(stmt).scalars().all()

    for intern in interns:
        try:
            compute_weekly_metrics_for_user(session, client, intern, start_of_week, today, corpus_token)
        except Exception as e:
            logger.error(f"Failed to compute metrics for intern {intern.id}: {e}")


def get_metric_trend(session, user_id: int, metric_key: str) -> Dict[str, Any]:
    """
    Returns the trend for a metric comparing current week against rolling average of previous 4 weeks.
    """
    stmt = (
        select(MetricTrend)
        .where(MetricTrend.user_id == user_id, MetricTrend.metric_key == metric_key)
        .order_by(MetricTrend.week_start_date.desc())
        .limit(5)
    )

    records = session.execute(stmt).scalars().all()
    if not records:
        return {"direction": "flat", "magnitude": 0.0, "current_value": None, "rolling_average": None}

    current = records[0].value
    if current is None:
        current = 0.0
    current = float(current)

    if len(records) == 1:
        return {"direction": "flat", "magnitude": 0.0, "current_value": current, "rolling_average": None}

    previous_values = [float(r.value) for r in records[1:] if r.value is not None]
    if not previous_values:
        return {"direction": "flat", "magnitude": 0.0, "current_value": current, "rolling_average": None}

    rolling_average = sum(previous_values) / len(previous_values)
    magnitude = current - rolling_average

    if magnitude > 0:
        direction = "improving"
    elif magnitude < 0:
        direction = "declining"
    else:
        direction = "flat"

    return {
        "direction": direction,
        "magnitude": abs(magnitude),
        "current_value": current,
        "rolling_average": rolling_average,
    }
