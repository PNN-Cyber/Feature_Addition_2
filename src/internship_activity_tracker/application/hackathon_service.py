from __future__ import annotations

from collections.abc import Iterable
from dataclasses import dataclass
from datetime import date

from sqlalchemy import select
from sqlalchemy.orm import Session

from internship_activity_tracker.application.access import can_access_batch
from internship_activity_tracker.application.exceptions import ForbiddenError, NotFoundError
from internship_activity_tracker.infrastructure.models import Hackathon, HackathonPhase, HackathonSubmission, User

ACCEPTED_STATUSES = {"accepted", "approved", "selected"}
REJECTED_STATUSES = {"rejected", "declined"}
PENDING_STATUSES = {"pending", "pending_review", "review", "in_review", "submitted"}


@dataclass(frozen=True)
class PhaseInput:
    id: int
    name: str
    start_date: date
    end_date: date


@dataclass(frozen=True)
class SubmissionInput:
    phase_id: int
    status: str


def _normalise_status(status: str) -> str:
    cleaned = status.strip().lower().replace("-", "_").replace(" ", "_")
    if cleaned in ACCEPTED_STATUSES:
        return "accepted"
    if cleaned in REJECTED_STATUSES:
        return "rejected"
    return "pending"


def build_phase_submission_counts(
    phases: Iterable[PhaseInput],
    submissions: Iterable[SubmissionInput],
) -> list[dict]:
    counts_by_phase: dict[int, dict[str, int]] = {}
    for submission in submissions:
        phase_counts = counts_by_phase.setdefault(
            submission.phase_id,
            {"total_submissions": 0, "accepted": 0, "rejected": 0, "pending": 0},
        )
        phase_counts["total_submissions"] += 1
        phase_counts[_normalise_status(submission.status)] += 1

    rows: list[dict] = []
    for phase in phases:
        counts = counts_by_phase.get(
            phase.id,
            {"total_submissions": 0, "accepted": 0, "rejected": 0, "pending": 0},
        )
        rows.append(
            {
                "phase_id": phase.id,
                "phase_name": phase.name,
                "start_date": phase.start_date,
                "end_date": phase.end_date,
                **counts,
            }
        )
    return rows


def get_phase_submission_counts(session: Session, current_user: User, hackathon_id: int) -> dict:
    hackathon = session.get(Hackathon, hackathon_id)
    if hackathon is None:
        raise NotFoundError("Hackathon not found.")
    if hackathon.batch_id is not None and not can_access_batch(session, current_user, hackathon.batch_id):
        raise ForbiddenError("You do not have access to this hackathon.")

    phases = session.scalars(
        select(HackathonPhase)
        .where(HackathonPhase.hackathon_id == hackathon_id)
        .order_by(HackathonPhase.position, HackathonPhase.start_date, HackathonPhase.id)
    ).all()
    submissions = session.scalars(
        select(HackathonSubmission).where(HackathonSubmission.hackathon_id == hackathon_id)
    ).all()

    phase_counts = build_phase_submission_counts(
        [
            PhaseInput(id=phase.id, name=phase.name, start_date=phase.start_date, end_date=phase.end_date)
            for phase in phases
        ],
        [SubmissionInput(phase_id=submission.phase_id, status=submission.status) for submission in submissions],
    )
    return {
        "hackathon_id": hackathon.id,
        "hackathon_name": hackathon.name,
        "phases": phase_counts,
    }
