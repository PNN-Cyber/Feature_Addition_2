from __future__ import annotations

import json
from datetime import datetime, timedelta

from sqlalchemy import select
from sqlalchemy.orm import Session, selectinload

from internship_activity_tracker.application.access import require_admin
from internship_activity_tracker.application.exceptions import ConflictError, NotFoundError
from internship_activity_tracker.application.serializers import hackathon_to_dict
from internship_activity_tracker.infrastructure.models import Hackathon, HackathonSeries, User

FREQUENCIES = ("daily", "weekly", "monthly", "custom")


def create_series(
    session: Session,
    actor: User,
    name: str,
    frequency: str,
    start_date: datetime,
    end_date: datetime,
    duration_hours: int = 24,
    interval: int = 1,
    description: str | None = None,
    batch_id: int | None = None,
    custom_dates: list[str] | None = None,
    max_team_size: int = 1,
) -> dict:
    require_admin(actor)
    name = name.strip()
    if not name:
        raise ConflictError("Series name cannot be empty.")
    if frequency not in FREQUENCIES:
        raise ConflictError(f"frequency must be one of: {', '.join(FREQUENCIES)}.")
    if end_date <= start_date:
        raise ConflictError("end_date must be after start_date.")

    if frequency == "custom" and custom_dates:
        parsed = []
        for d in custom_dates:
            try:
                parsed.append(datetime.fromisoformat(d))
            except ValueError:
                raise ConflictError(f"Invalid datetime in custom_dates: {d}")
        if any(d < start_date or d > end_date for d in parsed):
            raise ConflictError("All custom_dates must fall within the series start_date/end_date window.")
        custom_dates_json = json.dumps(custom_dates)
    else:
        custom_dates_json = None

    series = HackathonSeries(
        name=name,
        description=description,
        batch_id=batch_id,
        frequency=frequency,
        interval=interval,
        custom_dates=custom_dates_json,
        start_date=start_date,
        end_date=end_date,
        duration_hours=duration_hours,
        max_team_size=max_team_size,
        created_by=actor.id,
    )
    session.add(series)
    session.flush()
    session.refresh(series)
    return series_to_dict(series)


def generate_instances(
    session: Session,
    actor: User,
    series_id: int,
) -> dict:
    require_admin(actor)
    series = _load_series(session, series_id)

    dates = _compute_occurrences(series)
    existing = {h.start_date.isoformat(): h for h in series.hackathons}

    created = []
    for dt in dates:
        key = dt.isoformat()
        if key in existing:
            continue
        end = dt + timedelta(hours=series.duration_hours)
        hackathon = Hackathon(
            name=series.name,
            description=series.description,
            batch_id=series.batch_id,
            series_id=series.id,
            start_date=dt,
            end_date=end,
            max_team_size=series.max_team_size,
            status="draft",
            created_by=actor.id,
        )
        session.add(hackathon)
        session.flush()
        created.append(hackathon_to_dict(hackathon))

    session.refresh(series)
    return series_to_dict(series, hackathons_override=created)


def list_series(
    session: Session,
    actor: User,
) -> list[dict]:
    require_admin(actor)
    rows = session.scalars(
        select(HackathonSeries)
        .options(selectinload(HackathonSeries.hackathons))
        .order_by(HackathonSeries.created_at.desc())
    ).all()
    return [series_to_dict(r) for r in rows]


def get_series(
    session: Session,
    actor: User,
    series_id: int,
) -> dict:
    require_admin(actor)
    series = _load_series(session, series_id)
    return series_to_dict(series, include_hackathons=True)


def _load_series(session: Session, series_id: int) -> HackathonSeries:
    series = session.scalar(
        select(HackathonSeries).options(selectinload(HackathonSeries.hackathons)).where(HackathonSeries.id == series_id)
    )
    if series is None:
        raise NotFoundError("Series not found.")
    return series


def _compute_occurrences(series: HackathonSeries) -> list[datetime]:
    if series.frequency == "custom" and series.custom_dates:
        try:
            dates = json.loads(series.custom_dates)
        except (json.JSONDecodeError, TypeError):
            return []
        return [datetime.fromisoformat(d) for d in dates]

    results = []
    current = series.start_date
    while current <= series.end_date:
        results.append(current)
        if series.frequency == "daily":
            current += timedelta(days=series.interval)
        elif series.frequency == "weekly":
            current += timedelta(weeks=series.interval)
        elif series.frequency == "monthly":
            month = current.month + series.interval
            year = current.year + (month - 1) // 12
            month = ((month - 1) % 12) + 1
            try:
                current = current.replace(year=year, month=month)
            except ValueError:
                current = current + timedelta(days=30 * series.interval)
        else:
            break
    return results


def series_to_dict(
    series: HackathonSeries,
    include_hackathons: bool = False,
    hackathons_override: list[dict] | None = None,
) -> dict:
    result = {
        "id": series.id,
        "name": series.name,
        "description": series.description,
        "batch_id": series.batch_id,
        "frequency": series.frequency,
        "interval": series.interval,
        "custom_dates": json.loads(series.custom_dates) if series.custom_dates else None,
        "start_date": series.start_date,
        "end_date": series.end_date,
        "duration_hours": series.duration_hours,
        "max_team_size": series.max_team_size,
        "created_by": series.created_by,
        "created_at": series.created_at,
    }
    if include_hackathons:
        result["hackathons"] = [hackathon_to_dict(h) for h in (series.hackathons or [])]
    else:
        result["hackathons"] = []
    if hackathons_override is not None:
        result["hackathons"] = result["hackathons"] + hackathons_override
    return result
