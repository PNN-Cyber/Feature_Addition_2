from __future__ import annotations

from datetime import datetime

from sqlalchemy import select
from sqlalchemy.orm import Session, selectinload

from internship_activity_tracker.application.access import require_admin
from internship_activity_tracker.application.exceptions import ConflictError, NotFoundError
from internship_activity_tracker.application.serializers import hackathon_phase_to_dict, hackathon_to_dict
from internship_activity_tracker.infrastructure.models import Hackathon, HackathonPhase, User

STATUSES = ("draft", "active", "completed", "cancelled")


def _load_hackathon(session: Session, hackathon_id: int) -> Hackathon:
    hackathon = session.scalar(
        select(Hackathon)
        .options(selectinload(Hackathon.phases), selectinload(Hackathon.registrations))
        .where(Hackathon.id == hackathon_id)
    )
    if hackathon is None:
        raise NotFoundError("Hackathon not found.")
    return hackathon


def _load_phase(session: Session, hackathon_id: int, phase_id: int) -> HackathonPhase:
    phase = session.scalar(
        select(HackathonPhase).where(HackathonPhase.id == phase_id, HackathonPhase.hackathon_id == hackathon_id)
    )
    if phase is None:
        raise NotFoundError("Phase not found.")
    return phase


def _validate_window(start_date: datetime, end_date: datetime) -> None:
    if end_date <= start_date:
        raise ConflictError("end_date must be after start_date.")


def _validate_deadline_within_window(hackathon: Hackathon, deadline: datetime) -> None:
    if not (hackathon.start_date <= deadline <= hackathon.end_date):
        raise ConflictError("Phase submission_deadline must fall within the hackathon window.")


def create_hackathon(
    session: Session,
    actor: User,
    name: str,
    description: str | None,
    start_date: datetime,
    end_date: datetime,
    max_team_size: int = 1,
) -> dict:
    require_admin(actor)
    name = name.strip()
    if not name:
        raise ConflictError("Hackathon name cannot be empty.")
    _validate_window(start_date, end_date)

    hackathon = Hackathon(
        name=name,
        description=description,
        start_date=start_date,
        end_date=end_date,
        max_team_size=max_team_size,
        status="draft",
        created_by=actor.id,
    )
    session.add(hackathon)
    session.flush()
    session.refresh(hackathon)
    return hackathon_to_dict(hackathon)


def update_hackathon(
    session: Session,
    actor: User,
    hackathon_id: int,
    name: str | None = None,
    description: str | None = None,
    start_date: datetime | None = None,
    end_date: datetime | None = None,
    max_team_size: int | None = None,
    status: str | None = None,
) -> dict:
    require_admin(actor)
    hackathon = _load_hackathon(session, hackathon_id)

    if name is not None:
        name = name.strip()
        if not name:
            raise ConflictError("Hackathon name cannot be empty.")
        hackathon.name = name
    if description is not None:
        hackathon.description = description
    if max_team_size is not None:
        hackathon.max_team_size = max_team_size
    if status is not None:
        if status not in STATUSES:
            raise ConflictError(f"status must be one of: {', '.join(STATUSES)}.")
        hackathon.status = status

    new_start = start_date if start_date is not None else hackathon.start_date
    new_end = end_date if end_date is not None else hackathon.end_date
    if start_date is not None or end_date is not None:
        _validate_window(new_start, new_end)
        # Narrowing the window must not orphan existing phase deadlines outside it.
        for phase in hackathon.phases:
            if not (new_start <= phase.submission_deadline <= new_end):
                raise ConflictError(
                    f"Phase '{phase.name}' has a submission_deadline outside the requested hackathon window."
                )
        hackathon.start_date = new_start
        hackathon.end_date = new_end

    session.flush()
    session.refresh(hackathon)
    return hackathon_to_dict(hackathon)


def cancel_hackathon(session: Session, actor: User, hackathon_id: int) -> dict:
    """Soft-delete: mark the hackathon cancelled rather than removing the row."""
    require_admin(actor)
    hackathon = _load_hackathon(session, hackathon_id)
    hackathon.status = "cancelled"
    session.flush()
    session.refresh(hackathon)
    return hackathon_to_dict(hackathon)


def add_phase(
    session: Session,
    actor: User,
    hackathon_id: int,
    name: str,
    description: str | None,
    order: int,
    submission_deadline: datetime,
    max_score: float = 100.0,
) -> dict:
    require_admin(actor)
    hackathon = _load_hackathon(session, hackathon_id)
    name = name.strip()
    if not name:
        raise ConflictError("Phase name cannot be empty.")
    _validate_deadline_within_window(hackathon, submission_deadline)

    phase = HackathonPhase(
        hackathon_id=hackathon.id,
        name=name,
        description=description,
        order=order,
        submission_deadline=submission_deadline,
        max_score=max_score,
    )
    session.add(phase)
    session.flush()
    session.refresh(phase)
    return hackathon_phase_to_dict(phase)


def update_phase(
    session: Session,
    actor: User,
    hackathon_id: int,
    phase_id: int,
    name: str | None = None,
    description: str | None = None,
    order: int | None = None,
    submission_deadline: datetime | None = None,
    max_score: float | None = None,
) -> dict:
    require_admin(actor)
    hackathon = _load_hackathon(session, hackathon_id)
    phase = _load_phase(session, hackathon_id, phase_id)

    if name is not None:
        name = name.strip()
        if not name:
            raise ConflictError("Phase name cannot be empty.")
        phase.name = name
    if description is not None:
        phase.description = description
    if order is not None:
        phase.order = order
    if max_score is not None:
        phase.max_score = max_score
    if submission_deadline is not None:
        _validate_deadline_within_window(hackathon, submission_deadline)
        phase.submission_deadline = submission_deadline

    session.flush()
    session.refresh(phase)
    return hackathon_phase_to_dict(phase)


def delete_phase(session: Session, actor: User, hackathon_id: int, phase_id: int) -> None:
    require_admin(actor)
    _load_hackathon(session, hackathon_id)
    phase = _load_phase(session, hackathon_id, phase_id)
    session.delete(phase)
    session.flush()
