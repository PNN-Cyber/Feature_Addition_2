"""
Application service for hackathon phases, submissions, and analytics (Issue #32).
"""

from __future__ import annotations

from datetime import datetime, timezone
from typing import Any, Dict, List, Optional

from sqlalchemy import func, select
from sqlalchemy.orm import Session, selectinload

from internship_activity_tracker.application.exceptions import ConflictError, ForbiddenError, NotFoundError
from internship_activity_tracker.infrastructure.models import (
    Batch,
    Hackathon,
    HackathonPhase,
    HackathonSubmission,
    Team,
    User,
)


def _require_admin_or_mentor(actor: User) -> None:
    if actor.role not in ("admin", "mentor"):
        raise ForbiddenError("Mentor or admin access required.")


def create_hackathon(
    session: Session,
    actor: User,
    name: str,
    batch_id: Optional[int] = None,
    start_date: Optional[str] = None,
    end_date: Optional[str] = None,
    phases: Optional[List[dict]] = None,
) -> Hackathon:
    _require_admin_or_mentor(actor)

    existing = session.scalar(select(Hackathon).where(Hackathon.name == name))
    if existing:
        raise ConflictError(f"A hackathon with name '{name}' already exists.")

    if batch_id is not None:
        batch = session.get(Batch, batch_id)
        if not batch:
            raise NotFoundError("Specified batch not found.")

    hackathon = Hackathon(
        name=name,
        batch_id=batch_id,
        start_date=start_date,
        end_date=end_date,
    )
    session.add(hackathon)
    session.flush()

    if phases:
        for idx, p_data in enumerate(phases):
            phase = HackathonPhase(
                hackathon_id=hackathon.id,
                name=p_data["name"],
                start_date=p_data["start_date"],
                end_date=p_data["end_date"],
                order_index=p_data.get("order_index", idx),
            )
            session.add(phase)

    session.commit()
    return get_hackathon(session, hackathon.id)


def get_hackathon(session: Session, hackathon_id: int) -> Hackathon:
    hackathon = session.scalar(
        select(Hackathon).options(selectinload(Hackathon.phases)).where(Hackathon.id == hackathon_id)
    )
    if not hackathon:
        raise NotFoundError("Hackathon not found.")
    return hackathon


def list_hackathons(session: Session, batch_id: Optional[int] = None) -> List[Hackathon]:
    stmt = select(Hackathon).options(selectinload(Hackathon.phases))
    if batch_id is not None:
        stmt = stmt.where(Hackathon.batch_id == batch_id)
    stmt = stmt.order_by(Hackathon.id.desc())
    return list(session.scalars(stmt).all())


def create_phase(
    session: Session,
    actor: User,
    hackathon_id: int,
    name: str,
    start_date: str,
    end_date: str,
    order_index: int = 0,
) -> HackathonPhase:
    _require_admin_or_mentor(actor)
    hackathon = session.get(Hackathon, hackathon_id)
    if not hackathon:
        raise NotFoundError("Hackathon not found.")

    existing = session.scalar(
        select(HackathonPhase).where(
            HackathonPhase.hackathon_id == hackathon_id,
            HackathonPhase.name == name,
        )
    )
    if existing:
        raise ConflictError(f"Phase '{name}' already exists for this hackathon.")

    phase = HackathonPhase(
        hackathon_id=hackathon_id,
        name=name,
        start_date=start_date,
        end_date=end_date,
        order_index=order_index,
    )
    session.add(phase)
    session.commit()
    session.refresh(phase)
    return phase


def create_submission(
    session: Session,
    actor: User,
    phase_id: int,
    project_title: str,
    submission_url: Optional[str] = None,
    team_id: Optional[int] = None,
    status: str = "pending review",
) -> HackathonSubmission:
    phase = session.get(HackathonPhase, phase_id)
    if not phase:
        raise NotFoundError("Hackathon phase not found.")

    if team_id is not None:
        team = session.get(Team, team_id)
        if not team:
            raise NotFoundError("Specified team not found.")

    now_iso = datetime.now(timezone.utc).isoformat()
    submission = HackathonSubmission(
        hackathon_id=phase.hackathon_id,
        phase_id=phase_id,
        user_id=actor.id,
        team_id=team_id,
        project_title=project_title,
        submission_url=submission_url,
        status=status.lower(),
        submitted_at=now_iso,
    )
    session.add(submission)
    session.commit()
    session.refresh(submission)
    return submission


def list_submissions(
    session: Session,
    hackathon_id: Optional[int] = None,
    phase_id: Optional[int] = None,
) -> List[HackathonSubmission]:
    stmt = select(HackathonSubmission)
    if hackathon_id is not None:
        stmt = stmt.where(HackathonSubmission.hackathon_id == hackathon_id)
    if phase_id is not None:
        stmt = stmt.where(HackathonSubmission.phase_id == phase_id)
    stmt = stmt.order_by(HackathonSubmission.id.desc())
    return list(session.scalars(stmt).all())


def get_hackathon_analytics(session: Session, hackathon_id: int) -> Dict[str, Any]:
    """
    Calculate phase-wise submission counts (total, accepted, rejected, pending)
    and format chart and summary table fallback data (Issue #32).
    """
    hackathon = session.get(Hackathon, hackathon_id)
    if not hackathon:
        raise NotFoundError("Hackathon not found.")

    phases_data = []
    categories = []
    accepted_series = []
    rejected_series = []
    pending_series = []

    phases = list(
        session.scalars(
            select(HackathonPhase)
            .where(HackathonPhase.hackathon_id == hackathon_id)
            .order_by(HackathonPhase.order_index)
        ).all()
    )

    for phase in phases:
        # Query counts grouped by status
        counts = session.execute(
            select(HackathonSubmission.status, func.count(HackathonSubmission.id))
            .where(HackathonSubmission.phase_id == phase.id)
            .group_by(HackathonSubmission.status)
        ).all()

        status_counts = {status.lower(): count for status, count in counts}
        accepted = status_counts.get("accepted", 0)
        rejected = status_counts.get("rejected", 0)
        pending = status_counts.get("pending review", 0) + status_counts.get("pending", 0)
        total = accepted + rejected + pending

        record = {
            "phase_id": phase.id,
            "phase_name": phase.name,
            "start_date": phase.start_date,
            "end_date": phase.end_date,
            "total_submissions": total,
            "accepted": accepted,
            "rejected": rejected,
            "pending_review": pending,
        }
        phases_data.append(record)
        categories.append(phase.name)
        accepted_series.append(accepted)
        rejected_series.append(rejected)
        pending_series.append(pending)

    chart_data = {
        "categories": categories,
        "series": [
            {"name": "Accepted", "data": accepted_series},
            {"name": "Rejected", "data": rejected_series},
            {"name": "Pending Review", "data": pending_series},
        ],
    }

    return {
        "hackathon_id": hackathon.id,
        "hackathon_name": hackathon.name,
        "phases": phases_data,
        "chart_data": chart_data,
        "table_data": phases_data,
    }
