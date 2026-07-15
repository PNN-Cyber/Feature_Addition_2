from __future__ import annotations

import logging
import statistics
from datetime import date, datetime, timedelta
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
MENTOR_FACULTY_ENGAGEMENT_CONSISTENCY = "mentor_faculty_engagement_consistency"
VALID_METRIC_KEYS = {SUSTAINED_ENGAGEMENT_RATE, MENTOR_FACULTY_ENGAGEMENT_CONSISTENCY}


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


def _table_columns(db: Session, table_name: str) -> set[str]:
    bind = db.bind
    if bind is None or not check_table_exists(db, table_name):
        return set()
    return {column["name"] for column in inspect(bind).get_columns(table_name)}


def _first_existing(columns: set[str], candidates: tuple[str, ...]) -> str | None:
    return next((column for column in candidates if column in columns), None)


def _quoted_list(columns: list[str]) -> str:
    return ", ".join(f'"{column}"' for column in columns)


def _parse_datetime(value: Any) -> datetime | None:
    if value is None:
        return None
    if isinstance(value, datetime):
        return value
    if isinstance(value, date):
        return datetime.combine(value, datetime.min.time())
    try:
        return dateutil.parser.parse(str(value))
    except Exception:
        return None


def _parse_period(
    batches: list[Batch],
    scope_type: str,
    period_start: str | None,
    period_end: str | None,
) -> tuple[date, date]:
    start_date = dateutil.parser.parse(period_start).date() if period_start else None
    end_date = dateutil.parser.parse(period_end).date() if period_end else None

    if (not start_date or not end_date) and scope_type == "batch" and batches:
        if batches[0].start_date and not start_date:
            start_date = dateutil.parser.parse(batches[0].start_date).date()
        if batches[0].end_date and not end_date:
            end_date = dateutil.parser.parse(batches[0].end_date).date()

    if not end_date:
        end_date = date.today()
    if not start_date:
        start_date = end_date - timedelta(days=30)
    if start_date > end_date:
        raise ValueError("period_start must be before or equal to period_end")
    return start_date, end_date


def _scope_batches(db: Session, scope_type: str, scope_id: int | None) -> list[Batch]:
    if scope_type == "batch":
        if not scope_id:
            raise ValueError("scope_id is required for scope_type='batch'")
        batch = db.scalar(select(Batch).where(Batch.id == scope_id))
        if not batch:
            raise NotFoundError(f"Batch with id {scope_id} not found")
        return [batch]
    if scope_type == "org":
        return list(db.scalars(select(Batch)).all())
    raise ValueError(f"Invalid scope_type '{scope_type}'")


def _scope_interns(db: Session, batches: list[Batch]) -> list[User]:
    batch_ids = [batch.id for batch in batches]
    if not batch_ids:
        return []
    return list(db.scalars(select(User).where(User.role == "intern", User.batch_id.in_(batch_ids))).all())


def _in_period(value: Any, start_date: date, end_date: date) -> bool:
    parsed = _parse_datetime(value)
    if parsed is None:
        return False
    day = parsed.date()
    return start_date <= day <= end_date


def _rows_from_table(db: Session, table_name: str, columns: list[str]) -> list[dict[str, Any]]:
    if not columns:
        return []
    rows = db.execute(text(f'SELECT {_quoted_list(columns)} FROM "{table_name}"')).mappings().all()
    return [dict(row) for row in rows]


def _turnaround_consistency_score(
    turnaround_hours_by_supervisor: dict[Any, list[float]],
) -> tuple[float, dict[str, Any]]:
    supervisor_averages = [
        sum(hours) / len(hours) for hours in turnaround_hours_by_supervisor.values() if len(hours) > 0
    ]
    if not supervisor_averages:
        return 0.0, {"supervisor_count": 0, "approval_count": 0}

    mean_hours = sum(supervisor_averages) / len(supervisor_averages)
    if len(supervisor_averages) == 1 or mean_hours <= 0:
        consistency = 1.0
    else:
        consistency = 1 / (1 + (statistics.pstdev(supervisor_averages) / mean_hours))
    speed_score = max(0.0, 1 - min(mean_hours, 168.0) / 168.0)
    approval_count = sum(len(hours) for hours in turnaround_hours_by_supervisor.values())
    return (consistency * 0.65) + (speed_score * 0.35), {
        "supervisor_count": len(supervisor_averages),
        "approval_count": approval_count,
        "average_turnaround_hours": round(mean_hours, 2),
        "turnaround_consistency": round(consistency, 4),
        "turnaround_speed_score": round(speed_score, 4),
    }


def _approval_turnaround_signal(
    db: Session,
    table_name: str,
    supervisor_candidates: tuple[str, ...],
    intern_ids: set[int],
    start_date: date,
    end_date: date,
) -> tuple[dict[str, Any], set[Any]]:
    if not check_table_exists(db, table_name):
        return _signal(None, "unavailable", reason=f"{table_name} table is not available"), set()

    columns = _table_columns(db, table_name)
    supervisor_col = _first_existing(columns, supervisor_candidates)
    intern_col = _first_existing(columns, ("intern_id", "user_id", "student_id"))
    submitted_col = _first_existing(columns, ("submitted_at", "submitted_on", "created_at", "created_on"))
    approved_col = _first_existing(columns, ("approved_at", "approved_on", "reviewed_at", "decided_at", "updated_at"))
    status_col = _first_existing(columns, ("status", "approval_status"))

    required = [supervisor_col, submitted_col, approved_col]
    if any(column is None for column in required):
        return (
            _signal(
                None,
                "unavailable",
                reason=f"{table_name} must include supervisor, submitted, and approved timestamp columns",
            ),
            set(),
        )
    assert supervisor_col is not None
    assert submitted_col is not None
    assert approved_col is not None

    selected_columns = [
        column for column in (supervisor_col, intern_col, submitted_col, approved_col, status_col) if column
    ]
    rows = _rows_from_table(db, table_name, selected_columns)
    turnaround_hours_by_supervisor: dict[Any, list[float]] = {}
    supervisor_ids: set[Any] = set()

    for row in rows:
        if status_col and str(row.get(status_col) or "").strip().lower() not in {"", "approved", "accepted"}:
            continue
        if intern_col and intern_ids and row.get(intern_col) not in intern_ids:
            continue
        if not _in_period(row.get(submitted_col), start_date, end_date):
            continue
        submitted_at = _parse_datetime(row.get(submitted_col))
        approved_at = _parse_datetime(row.get(approved_col))
        supervisor_id = row.get(supervisor_col)
        if submitted_at is None or approved_at is None or supervisor_id is None:
            continue
        turnaround_hours = (approved_at - submitted_at).total_seconds() / 3600
        if turnaround_hours < 0:
            continue
        supervisor_ids.add(supervisor_id)
        turnaround_hours_by_supervisor.setdefault(supervisor_id, []).append(turnaround_hours)

    if not turnaround_hours_by_supervisor:
        return _signal(None, "no_data", reason=f"{table_name} has no matching approved worklogs"), supervisor_ids

    value, details = _turnaround_consistency_score(turnaround_hours_by_supervisor)
    return _signal(value, "measured", **details), supervisor_ids


def _site_visit_signal(
    db: Session,
    faculty_ids: set[Any],
    intern_ids: set[int],
    start_date: date,
    end_date: date,
) -> dict[str, Any]:
    table_name = "faculty_site_visits"
    if not check_table_exists(db, table_name):
        return _signal(None, "unavailable", reason=f"{table_name} table is not available")

    columns = _table_columns(db, table_name)
    faculty_col = _first_existing(columns, ("faculty_id", "user_id", "mentor_id", "supervisor_id"))
    intern_col = _first_existing(columns, ("intern_id", "student_id"))
    visit_col = _first_existing(columns, ("visited_at", "visit_date", "created_at", "date"))
    if not faculty_col or not visit_col:
        return _signal(None, "unavailable", reason="faculty_site_visits must include faculty and visit date columns")

    selected_columns = [column for column in (faculty_col, intern_col, visit_col) if column]
    rows = _rows_from_table(db, table_name, selected_columns)
    visits_by_faculty: dict[Any, int] = {}
    all_faculty_ids = set(faculty_ids)

    for row in rows:
        faculty_id = row.get(faculty_col)
        if faculty_id is None:
            continue
        all_faculty_ids.add(faculty_id)
        if intern_col and intern_ids and row.get(intern_col) not in intern_ids:
            continue
        if not _in_period(row.get(visit_col), start_date, end_date):
            continue
        visits_by_faculty[faculty_id] = visits_by_faculty.get(faculty_id, 0) + 1

    if not all_faculty_ids:
        return _signal(None, "no_assignment_source", reason="No faculty ids were found from approvals or site visits")

    counts = [visits_by_faculty.get(faculty_id, 0) for faculty_id in all_faculty_ids]
    average_visits = sum(counts) / len(counts)
    expected_visits = max(1, ((end_date - start_date).days + 1) / 30)
    frequency_score = min(1.0, average_visits / expected_visits)
    if len(counts) == 1 or average_visits <= 0:
        consistency = 1.0 if average_visits > 0 else 0.0
    else:
        consistency = 1 / (1 + (statistics.pstdev(counts) / average_visits))
    value = (consistency * 0.6) + (frequency_score * 0.4)
    return _signal(
        value,
        "measured",
        faculty_count=len(all_faculty_ids),
        visit_count=sum(counts),
        zero_visit_faculty_count=sum(1 for count in counts if count == 0),
        average_visits_per_faculty=round(average_visits, 2),
        visit_frequency_score=round(frequency_score, 4),
        visit_consistency=round(consistency, 4),
    )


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


def calculate_mentor_faculty_engagement_consistency(
    db: Session,
    scope_type: str,
    scope_id: int | None = None,
    period_start: str | None = None,
    period_end: str | None = None,
) -> dict[str, Any]:
    batches = _scope_batches(db, scope_type, scope_id)
    start_date, end_date = _parse_period(batches, scope_type, period_start, period_end)
    interns = _scope_interns(db, batches)
    intern_ids = {intern.id for intern in interns}

    mentor_approval_signal, _mentor_ids = _approval_turnaround_signal(
        db,
        "worklog_mentor_approvals",
        ("mentor_id", "approver_id", "reviewer_id", "user_id"),
        intern_ids,
        start_date,
        end_date,
    )
    faculty_approval_signal, faculty_ids = _approval_turnaround_signal(
        db,
        "worklog_faculty_approvals",
        ("faculty_id", "approver_id", "reviewer_id", "user_id"),
        intern_ids,
        start_date,
        end_date,
    )
    site_visit_signal = _site_visit_signal(db, faculty_ids, intern_ids, start_date, end_date)

    score = _weighted_average(
        [
            (mentor_approval_signal["value"], 0.4),
            (faculty_approval_signal["value"], 0.35),
            (site_visit_signal["value"], 0.25),
        ]
    )

    return {
        "scope_type": scope_type,
        "scope_id": scope_id,
        "period_start": start_date.isoformat(),
        "period_end": end_date.isoformat(),
        "total_interns": len(interns),
        "mentor_faculty_engagement_consistency": round(score, 4),
        "signals": {
            "mentor_approval_turnaround_consistency": mentor_approval_signal["value"],
            "faculty_approval_turnaround_consistency": faculty_approval_signal["value"],
            "faculty_site_visit_consistency": site_visit_signal["value"],
            "details": {
                "mentor_approval_turnaround_consistency": mentor_approval_signal,
                "faculty_approval_turnaround_consistency": faculty_approval_signal,
                "faculty_site_visit_consistency": site_visit_signal,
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
    metric_key: str = SUSTAINED_ENGAGEMENT_RATE,
) -> ProgramHealthSnapshot:
    if metric_key not in VALID_METRIC_KEYS:
        raise ValueError(f"Invalid metric_key '{metric_key}'")
    if metric_key == SUSTAINED_ENGAGEMENT_RATE:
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
    else:
        metrics = calculate_mentor_faculty_engagement_consistency(
            db,
            scope_type,
            scope_id=scope_id,
            period_start=period_start,
            period_end=period_end,
        )
    snapshot = ProgramHealthSnapshot(
        scope_type=scope_type,
        scope_id=scope_id,
        metric_key=metric_key,
        metric_value=metrics[metric_key],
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
