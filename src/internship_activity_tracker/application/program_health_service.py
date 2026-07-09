from __future__ import annotations

import logging
from datetime import date, timedelta
from typing import Any

import dateutil.parser
from sqlalchemy import bindparam, inspect, select, text
from sqlalchemy.orm import Session

from internship_activity_tracker.application import standup_service
from internship_activity_tracker.application.exceptions import NotFoundError
from internship_activity_tracker.infrastructure.models import Batch, ProgramHealthSnapshot, User
from internship_activity_tracker.services.weekly_performance.aggregator import aggregate_batch_interns

logger = logging.getLogger(__name__)

SUSTAINED_ENGAGEMENT_RATE = "sustained_engagement_rate"
VALID_METRIC_KEYS = {SUSTAINED_ENGAGEMENT_RATE}


def _signal(value: float | None, status: str, *, reason: str | None = None, **extra: Any) -> dict[str, Any]:
    payload: dict[str, Any] = {"value": round(value, 4) if value is not None else None, "status": status}
    if reason:
        payload["reason"] = reason
    payload.update(extra)
    return payload


def _weighted_average(signals: list[tuple[float | None, float]]) -> float:
    usable = [(value, weight) for value, weight in signals if value is not None]
    if not usable:
        return 0.0
    total_weight = sum(weight for _, weight in usable)
    if total_weight <= 0:
        return 0.0
    return sum(float(value) * weight for value, weight in usable) / total_weight


def check_table_exists(db: Session, table_name: str) -> bool:
    bind = db.bind
    if bind is None:
        return False
    inspector = inspect(bind)
    return inspector.has_table(table_name)


def calculate_sustained_engagement_rate(
    db: Session,
    gl_client: Any,
    corpus_token: str | None,
    scope_type: str,
    scope_id: int | None = None,
    period_start: str | None = None,
    period_end: str | None = None,
    actor: User | None = None,
) -> dict[str, Any]:
    if scope_type == "batch":
        if not scope_id:
            raise ValueError("scope_id is required for scope_type='batch'")
        batch = db.scalar(select(Batch).where(Batch.id == scope_id))
        if not batch:
            raise NotFoundError(f"Batch with id {scope_id} not found")
        batches = [batch]
    elif scope_type == "org":
        batches = list(db.scalars(select(Batch)).all())
    else:
        raise ValueError(f"Invalid scope_type '{scope_type}'")

    start_date = None
    end_date = None

    if period_start:
        start_date = dateutil.parser.parse(period_start).date()
    if period_end:
        end_date = dateutil.parser.parse(period_end).date()

    if not start_date or not end_date:
        if scope_type == "batch":
            if batches[0].start_date and batches[0].end_date:
                if not start_date:
                    start_date = dateutil.parser.parse(batches[0].start_date).date()
                if not end_date:
                    end_date = dateutil.parser.parse(batches[0].end_date).date()

    if not end_date:
        end_date = date.today()
    if not start_date:
        start_date = end_date - timedelta(days=30)

    if start_date > end_date:
        raise ValueError("period_start must be before or equal to period_end")

    start_str = start_date.isoformat()
    end_str = end_date.isoformat()

    batch_ids = [b.id for b in batches]
    interns = list(db.scalars(select(User).where(User.role == "intern", User.batch_id.in_(batch_ids))).all())

    if not interns:
        return {
            "scope_type": scope_type,
            "scope_id": scope_id,
            "period_start": start_str,
            "period_end": end_str,
            "total_interns": 0,
            "sustained_engagement_rate": 1.0,
            "signals": {
                "gitlab_persistence": 1.0,
                "standup_persistence": 1.0,
                "course_persistence": None,
                "approval_rate": 1.0,
                "attrition_adjustment": 1.0,
                "details": {
                    "gitlab_persistence": _signal(1.0, "no_interns"),
                    "standup_persistence": _signal(1.0, "no_interns"),
                    "course_persistence": _signal(
                        None, "unavailable", reason="learning integration #58 is not available"
                    ),
                    "approval_rate": _signal(1.0, "no_interns"),
                    "attrition_adjustment": _signal(1.0, "no_interns"),
                },
            },
        }

    intern_ids = [i.id for i in interns]
    intern_rows = [
        {
            "gitlab_username": i.gitlab_username or "",
            "corpus_username": i.corpus_username or "",
            "name": i.name or i.gitlab_username or "",
        }
        for i in interns
    ]

    gitlab_persisted_fraction = 1.0
    gitlab_active_count = 0
    gitlab_persisting_count = 0
    gitlab_signal_status = "measured"
    gitlab_signal_reason = None

    total_days = (end_date - start_date).days + 1
    threshold_days = max(2, int(total_days * 0.2))
    threshold_date = end_date - timedelta(days=threshold_days)
    threshold_str = threshold_date.isoformat()

    try:
        weekly_activities = aggregate_batch_interns(gl_client, intern_rows, start_date, end_date)
        for act in weekly_activities:
            has_activity = False
            has_persisting = False
            for d_str, day_data in act.daily_data.items():
                gl = day_data.get("gitlab", {})
                commits = gl.get("commits", 0)
                mrs = gl.get("mrs", 0)
                issues = gl.get("issues", 0)
                if commits > 0 or mrs > 0 or issues > 0:
                    has_activity = True
                    if d_str >= threshold_str:
                        has_persisting = True
            if not has_activity:
                continue
            gitlab_active_count += 1
            if has_persisting:
                gitlab_persisting_count += 1
        if gitlab_active_count > 0:
            gitlab_persisted_fraction = gitlab_persisting_count / gitlab_active_count
        else:
            gitlab_signal_status = "no_activity"
    except Exception as exc:
        logger.warning("Failed to fetch GitLab activity for sustained engagement: %s", exc)
        gitlab_persisted_fraction = 0.85
        gitlab_signal_status = "fallback"
        gitlab_signal_reason = str(exc) or type(exc).__name__

    standup_persistence = 1.0
    standup_signal_status = "measured"
    standup_signal_reason = None
    if corpus_token:
        try:
            standup_actor = actor or interns[0]
            mid_days = total_days // 2
            mid_date = start_date + timedelta(days=mid_days)
            mid_str = mid_date.isoformat()

            analytics = standup_service.get_standup_analytics(
                db,
                standup_actor,
                corpus_token,
                start_str,
                end_str,
                batch_id=scope_id,
            )
            daily_totals = analytics.get("intern_daily_totals", {})
            persistent_scores = []

            for _, date_map in daily_totals.items():
                first_half_subs = 0
                second_half_subs = 0
                for d_str, count in date_map.items():
                    if d_str <= mid_str:
                        first_half_subs += count
                    else:
                        second_half_subs += count

                first_half_days = max(1, mid_days + 1)
                second_half_days = max(1, total_days - first_half_days)

                rate_1 = first_half_subs / first_half_days
                rate_2 = second_half_subs / second_half_days

                if rate_1 > 0:
                    persistent_scores.append(min(1.0, rate_2 / rate_1))
                elif rate_2 > 0:
                    persistent_scores.append(1.0)

            if persistent_scores:
                standup_persistence = sum(persistent_scores) / len(persistent_scores)
            else:
                standup_signal_status = "no_standups"
        except Exception as exc:
            logger.warning("Failed to fetch Standup activity for sustained engagement: %s", exc)
            standup_persistence = 0.82
            standup_signal_status = "fallback"
            standup_signal_reason = str(exc) or type(exc).__name__
    else:
        standup_persistence = 0.82
        standup_signal_status = "fallback"
        standup_signal_reason = "Corpus token not available"

    course_persistence = None

    approval_rate = 1.0
    approval_signal_status = "measured"
    approval_signal_reason = None
    if check_table_exists(db, "overall_approvals"):
        try:
            query = text(
                "SELECT COUNT(DISTINCT user_id) FROM overall_approvals WHERE status = 'approved' AND user_id IN :user_ids"
            ).bindparams(bindparam("user_ids", expanding=True))
            approved_count = db.execute(query, {"user_ids": tuple(intern_ids)}).scalar() or 0
            approval_rate = approved_count / len(intern_ids)
        except Exception as exc:
            logger.warning("Failed to query overall_approvals: %s", exc)
            approval_rate = 0.8
            approval_signal_status = "fallback"
            approval_signal_reason = str(exc) or type(exc).__name__
    else:
        approval_rate = 0.8
        approval_signal_status = "fallback"
        approval_signal_reason = "overall_approvals table is not available"

    attrition_adjustment = 1.0
    unresolved_misses = 0
    abandoned_plans = 0
    attrition_signal_status = "measured"
    attrition_signal_reasons: list[str] = []

    if check_table_exists(db, "deadline_miss_events"):
        try:
            query = text(
                "SELECT COUNT(*) FROM deadline_miss_events WHERE resolved = False AND user_id IN :user_ids"
            ).bindparams(bindparam("user_ids", expanding=True))
            unresolved_misses = db.execute(query, {"user_ids": tuple(intern_ids)}).scalar() or 0
        except Exception as exc:
            logger.warning("Failed to query deadline_miss_events: %s", exc)
            attrition_signal_status = "partial"
            attrition_signal_reasons.append(str(exc) or type(exc).__name__)
    else:
        attrition_signal_status = "partial"
        attrition_signal_reasons.append("deadline_miss_events table is not available")

    if check_table_exists(db, "improvement_plans"):
        try:
            query = text(
                "SELECT COUNT(*) FROM improvement_plans WHERE status = 'abandoned' AND user_id IN :user_ids"
            ).bindparams(bindparam("user_ids", expanding=True))
            abandoned_plans = db.execute(query, {"user_ids": tuple(intern_ids)}).scalar() or 0
        except Exception as exc:
            logger.warning("Failed to query improvement_plans: %s", exc)
            attrition_signal_status = "partial"
            attrition_signal_reasons.append(str(exc) or type(exc).__name__)
    else:
        attrition_signal_status = "partial"
        attrition_signal_reasons.append("improvement_plans table is not available")

    total_risk_events = unresolved_misses + abandoned_plans
    if total_risk_events > 0:
        penalty = min(0.5, total_risk_events * 0.02)
        attrition_adjustment = 1.0 - penalty

    weighted_base = _weighted_average(
        [
            (gitlab_persisted_fraction, 0.3),
            (standup_persistence, 0.3),
            (course_persistence, 0.1),
            (approval_rate, 0.3),
        ]
    )
    sustained_engagement_rate = round(weighted_base * attrition_adjustment, 4)

    return {
        "scope_type": scope_type,
        "scope_id": scope_id,
        "period_start": start_str,
        "period_end": end_str,
        "total_interns": len(interns),
        "sustained_engagement_rate": sustained_engagement_rate,
        "signals": {
            "gitlab_persistence": round(gitlab_persisted_fraction, 4),
            "standup_persistence": round(standup_persistence, 4),
            "course_persistence": None,
            "approval_rate": round(approval_rate, 4),
            "attrition_adjustment": round(attrition_adjustment, 4),
            "raw_gitlab_active_count": gitlab_active_count,
            "raw_gitlab_persisting_count": gitlab_persisting_count,
            "raw_unresolved_misses": unresolved_misses,
            "raw_abandoned_plans": abandoned_plans,
            "details": {
                "gitlab_persistence": _signal(
                    gitlab_persisted_fraction,
                    gitlab_signal_status,
                    reason=gitlab_signal_reason,
                    active_count=gitlab_active_count,
                    persisting_count=gitlab_persisting_count,
                ),
                "standup_persistence": _signal(
                    standup_persistence,
                    standup_signal_status,
                    reason=standup_signal_reason,
                ),
                "course_persistence": _signal(
                    None,
                    "unavailable",
                    reason="learning integration #58 is not available",
                ),
                "approval_rate": _signal(approval_rate, approval_signal_status, reason=approval_signal_reason),
                "attrition_adjustment": _signal(
                    attrition_adjustment,
                    attrition_signal_status,
                    reason="; ".join(attrition_signal_reasons) or None,
                    unresolved_misses=unresolved_misses,
                    abandoned_plans=abandoned_plans,
                ),
            },
        },
    }


def record_program_health_snapshot(
    db: Session,
    gl_client: Any,
    corpus_token: str | None,
    scope_type: str,
    scope_id: int | None = None,
    period_start: str | None = None,
    period_end: str | None = None,
    actor: User | None = None,
) -> ProgramHealthSnapshot:
    metrics = calculate_sustained_engagement_rate(
        db,
        gl_client,
        corpus_token,
        scope_type,
        scope_id,
        period_start,
        period_end,
        actor=actor,
    )
    snapshot = ProgramHealthSnapshot(
        scope_type=scope_type,
        scope_id=scope_id,
        metric_key="sustained_engagement_rate",
        metric_value=metrics["sustained_engagement_rate"],
        period_start=metrics["period_start"],
        period_end=metrics["period_end"],
    )
    db.add(snapshot)
    db.flush()
    db.refresh(snapshot)
    return snapshot


def get_program_health_snapshots(
    db: Session,
    scope_type: str | None = None,
    scope_id: int | None = None,
    metric_key: str | None = SUSTAINED_ENGAGEMENT_RATE,
) -> list[ProgramHealthSnapshot]:
    if metric_key and metric_key not in VALID_METRIC_KEYS:
        raise ValueError(f"Invalid metric_key '{metric_key}'")
    query = select(ProgramHealthSnapshot)
    if scope_type:
        query = query.where(ProgramHealthSnapshot.scope_type == scope_type)
    if scope_id is not None:
        query = query.where(ProgramHealthSnapshot.scope_id == scope_id)
    if metric_key:
        query = query.where(ProgramHealthSnapshot.metric_key == metric_key)
    query = query.order_by(ProgramHealthSnapshot.recorded_at.asc())
    return list(db.scalars(query).all())
