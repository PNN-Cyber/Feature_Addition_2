from __future__ import annotations

from datetime import date, timedelta

import sqlalchemy
from sqlalchemy import select
from sqlalchemy.orm import Session

from internship_activity_tracker.application import standup_service
from internship_activity_tracker.application.access import require_role
from internship_activity_tracker.infrastructure.models import User

UNKNOWN_INSTITUTION = "Unknown"

VALID_SORT_FIELDS = {
    "intern_count",
    "avg_score",
    "avg_standup_rate",
    "avg_audio_contributions",
    "avg_time_logged_hours",
}


def _institution_key(user: User) -> tuple[str, str | None]:
    """Return (display_name, institution_id) for grouping. Missing/blank
    institution_name always maps to the 'Unknown' bucket, per acceptance
    criteria, regardless of whether institution_id is set."""
    name = (user.institution_name or "").strip()
    if not name:
        return UNKNOWN_INSTITUTION, None
    return name, user.institution_id


def _accessible_scoped_users(session: Session, actor: User, batch_id: int | None) -> list[User]:
    """Mentor/admin-only listing of interns, optionally filtered by batch."""
    from internship_activity_tracker.application.access import mentor_batch_ids

    stmt = select(User).where(User.role == "intern")
    if batch_id is not None:
        stmt = stmt.where(User.batch_id == batch_id)
    elif actor.role == "mentor":
        allowed = mentor_batch_ids(session, actor)
        stmt = stmt.where(User.batch_id.in_(allowed)) if allowed else stmt.where(sqlalchemy.false())
    return list(session.scalars(stmt).all())


def _standup_rate_and_audio_by_username(
    session: Session,
    actor: User,
    corpus_token: str,
    batch_id: int | None,
    days: int,
) -> dict[str, dict]:
    """Reuses standup_service.get_standup_analytics to get per-intern
    submission counts and audio contributions over a rolling window."""
    end = date.today()
    start = end - timedelta(days=days - 1)
    analytics = standup_service.get_standup_analytics(
        session,
        actor,
        corpus_token,
        start.isoformat(),
        end.isoformat(),
        batch_id=batch_id,
    )
    by_username: dict[str, dict] = {}
    for row in analytics.get("interns", []):
        uid = row["intern_id"]
        completed_days = sum(1 for v in row.get("daily_totals", {}).values() if v > 0)
        by_username[uid] = {
            "score": row.get("score", 0),
            "audio_contributions": row.get("upload_count", 0),
            "submission_rate": completed_days / days if days else 0.0,
        }
    return by_username


def get_institution_analytics(
    session: Session,
    actor: User,
    corpus_token: str,
    *,
    batch_id: int | None = None,
    sort_by: str = "intern_count",
    descending: bool = True,
    window_days: int = 7,
) -> dict:
    """Mentor/admin-only institution-wise performance analytics."""
    require_role(actor, "mentor", "admin")

    if sort_by not in VALID_SORT_FIELDS:
        sort_by = "intern_count"

    users = _accessible_scoped_users(session, actor, batch_id)
    metrics_by_username = _standup_rate_and_audio_by_username(session, actor, corpus_token, batch_id, window_days)

    groups: dict[str, dict] = {}
    for user in users:
        name, institution_id = _institution_key(user)
        bucket = groups.setdefault(
            name,
            {
                "institution_name": name,
                "institution_id": institution_id,
                "intern_count": 0,
                "_scores": [],
                "_rates": [],
                "_audio": [],
                "intern_ids": [],
            },
        )
        bucket["intern_count"] += 1
        bucket["intern_ids"].append(user.id)
        m = metrics_by_username.get(user.corpus_username, {})
        bucket["_scores"].append(m.get("score", 0))
        bucket["_rates"].append(m.get("submission_rate", 0.0))
        bucket["_audio"].append(m.get("audio_contributions", 0))

    def _avg(values: list[float]) -> float:
        return round(sum(values) / len(values), 2) if values else 0.0

    rows = []
    for bucket in groups.values():
        rows.append(
            {
                "institution_name": bucket["institution_name"],
                "institution_id": bucket["institution_id"],
                "intern_count": bucket["intern_count"],
                "avg_score": _avg(bucket["_scores"]),
                "avg_standup_rate": _avg(bucket["_rates"]),
                "avg_audio_contributions": _avg(bucket["_audio"]),
                "avg_time_logged_hours": 0.0,
                "intern_ids": bucket["intern_ids"],
            }
        )

    rows.sort(key=lambda r: r[sort_by], reverse=descending)

    return {
        "batch_id": batch_id,
        "window_days": window_days,
        "sort_by": sort_by,
        "institutions": rows,
    }


def get_institution_drilldown(
    session: Session,
    actor: User,
    corpus_token: str,
    institution_name: str,
    *,
    batch_id: int | None = None,
    window_days: int = 7,
) -> dict:
    """Returns individual interns for one institution, for drill-down."""
    require_role(actor, "mentor", "admin")

    users = _accessible_scoped_users(session, actor, batch_id)
    metrics_by_username = _standup_rate_and_audio_by_username(session, actor, corpus_token, batch_id, window_days)

    target = institution_name.strip() or UNKNOWN_INSTITUTION
    matched = [u for u in users if _institution_key(u)[0] == target]

    interns = []
    for user in matched:
        m = metrics_by_username.get(user.corpus_username, {})
        interns.append(
            {
                "id": user.id,
                "name": user.name,
                "corpus_username": user.corpus_username,
                "batch_id": user.batch_id,
                "batch_name": user.batch.name if user.batch else "",
                "score": m.get("score", 0),
                "submission_rate": m.get("submission_rate", 0.0),
                "audio_contributions": m.get("audio_contributions", 0),
            }
        )

    return {"institution_name": target, "interns": interns}
