from __future__ import annotations

from datetime import datetime, timezone

from sqlalchemy import func, select
from sqlalchemy.orm import Session, selectinload

from internship_activity_tracker.application.access import require_admin, require_role
from internship_activity_tracker.application.exceptions import BadRequestError, ConflictError, NotFoundError
from internship_activity_tracker.application.serializers import (
    hackathon_detail_to_dict,
    hackathon_list_to_dict,
    hackathon_phase_to_dict,
    hackathon_to_dict,
    leaderboard_entry_to_dict,
    registration_to_dict,
    submission_to_dict,
)
from internship_activity_tracker.infrastructure.models import (
    Hackathon,
    HackathonPhase,
    HackathonRegistration,
    HackathonSubmission,
    HackathonSubmissionFile,
    Team,
    User,
)

STATUSES = ("draft", "active", "completed", "cancelled")
_VALID_TRANSITIONS = {
    "draft": {"active", "cancelled"},
    "active": {"completed", "cancelled"},
    "completed": set(),
    "cancelled": set(),
}


def _utc_now() -> datetime:
    return datetime.now(timezone.utc).replace(tzinfo=None)


def _as_utc_naive(value: datetime) -> datetime:
    if value.tzinfo is None:
        return value
    return value.astimezone(timezone.utc).replace(tzinfo=None)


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


def _validate_status_transition(current: str, new: str) -> None:
    allowed = _VALID_TRANSITIONS.get(current, set())
    if new not in allowed:
        raise ConflictError(f"Cannot transition status from '{current}' to '{new}'.")


def _ensure_registered(session: Session, hackathon_id: int, user_id: int) -> HackathonRegistration:
    reg = session.scalar(
        select(HackathonRegistration).where(
            HackathonRegistration.hackathon_id == hackathon_id,
            HackathonRegistration.user_id == user_id,
        )
    )
    if reg is None:
        raise ConflictError("You are not registered for this hackathon.")
    return reg


# ── list / get ──


_VIRTUAL_STATUS_MAP = {
    "upcoming": ("draft",),
    "active": ("active",),
    "past": ("completed", "cancelled"),
    "completed": ("completed",),
}

_PAGE_DEFAULT = 1
_PER_PAGE_DEFAULT = 20
_PER_PAGE_MAX = 100


def list_hackathons(
    session: Session,
    actor: User,
    status: str | None = None,
    batch_id: int | None = None,
    page: int = _PAGE_DEFAULT,
    per_page: int = _PER_PAGE_DEFAULT,
) -> dict:
    now = _utc_now()
    query = select(Hackathon).options(selectinload(Hackathon.phases), selectinload(Hackathon.registrations))
    if status:
        mapped = _VIRTUAL_STATUS_MAP.get(status)
        if mapped is not None:
            query = query.where(Hackathon.status.in_(mapped))
            if status == "upcoming":
                query = query.where(Hackathon.start_date > now)
            elif status == "past":
                query = query.where(Hackathon.end_date < now)
        else:
            if status not in STATUSES:
                raise ConflictError(f"status must be one of: upcoming, active, past, completed, {', '.join(STATUSES)}.")
            query = query.where(Hackathon.status == status)

    if batch_id is not None:
        query = query.where(Hackathon.batch_id == batch_id)

    count_query = select(func.count()).select_from(Hackathon)
    if status:
        mapped = _VIRTUAL_STATUS_MAP.get(status)
        if mapped is not None:
            count_query = count_query.where(Hackathon.status.in_(mapped))
            if status == "upcoming":
                count_query = count_query.where(Hackathon.start_date > now)
            elif status == "past":
                count_query = count_query.where(Hackathon.end_date < now)
        else:
            count_query = count_query.where(Hackathon.status == status)
    if batch_id is not None:
        count_query = count_query.where(Hackathon.batch_id == batch_id)
    total = session.scalar(count_query) or 0

    query = query.order_by(Hackathon.created_at.desc())
    query = query.offset((page - 1) * per_page).limit(per_page)
    hackathons = session.scalars(query).all()

    return {
        "hackathons": [hackathon_list_to_dict(h, actor.id) for h in hackathons],
        "total": total,
        "page": page,
        "per_page": per_page,
        "total_pages": max(1, (total + per_page - 1) // per_page),
    }


def _load_user_submissions(session: Session, hackathon_id: int, user_id: int) -> dict[int, HackathonSubmission]:
    subs = session.scalars(
        select(HackathonSubmission).where(
            HackathonSubmission.hackathon_id == hackathon_id,
            HackathonSubmission.user_id == user_id,
        )
    ).all()
    return {s.phase_id: s for s in subs}


def get_hackathon(session: Session, actor: User, hackathon_id: int) -> dict:
    hackathon = _load_hackathon(session, hackathon_id)
    user_subs = _load_user_submissions(session, hackathon_id, actor.id)
    return hackathon_detail_to_dict(hackathon, actor.id, user_subs)


# ── create / update / cancel ──


def create_hackathon(
    session: Session,
    actor: User,
    name: str,
    description: str | None,
    start_date: datetime,
    end_date: datetime,
    max_team_size: int = 1,
    batch_id: int | None = None,
) -> dict:
    require_admin(actor)
    start_date = _as_utc_naive(start_date)
    end_date = _as_utc_naive(end_date)
    name = name.strip()
    if not name:
        raise ConflictError("Hackathon name cannot be empty.")
    _validate_window(start_date, end_date)

    hackathon = Hackathon(
        name=name,
        description=description,
        batch_id=batch_id,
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
    batch_id: int | None = None,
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
    if batch_id is not None:
        hackathon.batch_id = batch_id
    if max_team_size is not None:
        hackathon.max_team_size = max_team_size
    if status is not None:
        if status not in STATUSES:
            raise ConflictError(f"status must be one of: {', '.join(STATUSES)}.")
        _validate_status_transition(hackathon.status, status)
        hackathon.status = status

    new_start = _as_utc_naive(start_date) if start_date is not None else hackathon.start_date
    new_end = _as_utc_naive(end_date) if end_date is not None else hackathon.end_date
    if start_date is not None or end_date is not None:
        _validate_window(new_start, new_end)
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
    require_admin(actor)
    hackathon = _load_hackathon(session, hackathon_id)
    if hackathon.status == "cancelled":
        raise ConflictError("Hackathon is already cancelled.")
    _validate_status_transition(hackathon.status, "cancelled")
    hackathon.status = "cancelled"
    session.flush()
    session.refresh(hackathon)
    return hackathon_to_dict(hackathon)


# ── phases ──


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
    submission_deadline = _as_utc_naive(submission_deadline)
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
        submission_deadline = _as_utc_naive(submission_deadline)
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


# ── registrations ──


def register_for_hackathon(
    session: Session,
    actor: User,
    hackathon_id: int,
    team_id: int | None = None,
) -> dict:
    require_role(actor, "intern")
    hackathon = _load_hackathon(session, hackathon_id)
    if hackathon.status not in ("draft", "active"):
        raise ConflictError("Cannot register for a hackathon that is not draft or active.")

    now = _utc_now()
    if hackathon.start_date <= now:
        raise ConflictError("Cannot register for a hackathon that has already started.")

    existing = session.scalar(
        select(HackathonRegistration).where(
            HackathonRegistration.hackathon_id == hackathon_id,
            HackathonRegistration.user_id == actor.id,
        )
    )
    if existing:
        raise ConflictError("You are already registered for this hackathon.")

    if team_id is not None:
        team = session.get(Team, team_id)
        if team is None:
            raise NotFoundError("Team not found.")

    reg = HackathonRegistration(
        hackathon_id=hackathon_id,
        user_id=actor.id,
        team_id=team_id,
    )
    session.add(reg)
    session.flush()
    session.refresh(reg)
    return registration_to_dict(reg)


def unregister_from_hackathon(session: Session, actor: User, hackathon_id: int) -> None:
    require_role(actor, "intern")
    _load_hackathon(session, hackathon_id)
    reg = _ensure_registered(session, hackathon_id, actor.id)
    session.delete(reg)
    session.flush()


# ── submissions ──


def submit_work(
    session: Session,
    actor: User,
    hackathon_id: int,
    phase_id: int,
    file_urls: list[str] | None = None,
    notes: str | None = None,
) -> dict:
    require_role(actor, "intern")
    hackathon = _load_hackathon(session, hackathon_id)
    phase = _load_phase(session, hackathon_id, phase_id)

    if hackathon.status != "active":
        raise ConflictError("Can only submit to an active hackathon.")
    if _utc_now() > phase.submission_deadline:
        raise BadRequestError("The submission deadline for this phase has passed.")

    _ensure_registered(session, hackathon_id, actor.id)

    existing = session.scalar(
        select(HackathonSubmission).where(
            HackathonSubmission.phase_id == phase_id,
            HackathonSubmission.user_id == actor.id,
        )
    )
    if existing:
        raise ConflictError("You have already submitted for this phase.")

    sub = HackathonSubmission(
        hackathon_id=hackathon_id,
        phase_id=phase_id,
        user_id=actor.id,
        notes=notes,
    )
    session.add(sub)
    session.flush()

    if file_urls:
        for i, url in enumerate(file_urls):
            session.add(HackathonSubmissionFile(submission_id=sub.id, file_url=url, order=i))
        session.flush()

    session.refresh(sub, attribute_names=["files"])
    return submission_to_dict(sub)


def list_submissions(
    session: Session,
    actor: User,
    hackathon_id: int,
    phase_id: int,
) -> list[dict]:
    _load_hackathon(session, hackathon_id)
    _load_phase(session, hackathon_id, phase_id)

    query = (
        select(HackathonSubmission)
        .options(selectinload(HackathonSubmission.files))
        .where(
            HackathonSubmission.hackathon_id == hackathon_id,
            HackathonSubmission.phase_id == phase_id,
        )
    )

    if actor.role == "intern":
        query = query.where(HackathonSubmission.user_id == actor.id)

    query = query.order_by(HackathonSubmission.submitted_at.desc())
    submissions = session.scalars(query).all()
    return [submission_to_dict(s) for s in submissions]


def score_submission(
    session: Session,
    actor: User,
    hackathon_id: int,
    phase_id: int,
    submission_id: int,
    score: float,
    notes: str | None = None,
) -> dict:
    require_role(actor, "admin", "mentor")
    _load_hackathon(session, hackathon_id)
    phase = _load_phase(session, hackathon_id, phase_id)

    sub = session.scalar(
        select(HackathonSubmission)
        .options(selectinload(HackathonSubmission.files))
        .where(
            HackathonSubmission.id == submission_id,
            HackathonSubmission.phase_id == phase_id,
            HackathonSubmission.hackathon_id == hackathon_id,
        )
    )
    if sub is None:
        raise NotFoundError("Submission not found.")
    if score > phase.max_score:
        raise ConflictError(f"Score cannot exceed the phase max_score of {phase.max_score}.")

    sub.score = score
    sub.evaluator_id = actor.id
    sub.evaluated_at = func.now()
    if notes is not None:
        sub.notes = notes
    session.flush()
    session.refresh(sub, attribute_names=["files"])
    return submission_to_dict(sub)


# ── my-submissions ──


def list_my_submissions(
    session: Session,
    actor: User,
    hackathon_id: int,
) -> list[dict]:
    require_role(actor, "intern")
    _load_hackathon(session, hackathon_id)

    subs = session.scalars(
        select(HackathonSubmission)
        .options(selectinload(HackathonSubmission.files))
        .where(
            HackathonSubmission.hackathon_id == hackathon_id,
            HackathonSubmission.user_id == actor.id,
        )
        .order_by(HackathonSubmission.submitted_at.desc())
    ).all()

    return [submission_to_dict(s) for s in subs]


# ── leaderboard ──


def get_leaderboard(
    session: Session,
    actor: User,
    hackathon_id: int,
) -> dict:
    _load_hackathon(session, hackathon_id)

    subs = session.execute(
        select(
            HackathonSubmission.user_id,
            func.coalesce(func.sum(HackathonSubmission.score), 0),
            func.count(HackathonSubmission.id),
        )
        .where(
            HackathonSubmission.hackathon_id == hackathon_id,
            HackathonSubmission.score.isnot(None),
        )
        .group_by(HackathonSubmission.user_id)
        .order_by(func.sum(HackathonSubmission.score).desc())
    ).all()

    user_ids = [row[0] for row in subs]
    users = {u.id: u for u in session.scalars(select(User).where(User.id.in_(user_ids))).all()} if user_ids else {}

    entries = []
    for rank, (uid, total_score, sub_count) in enumerate(subs, start=1):
        user = users.get(uid)
        if user is None:
            continue
        entries.append(leaderboard_entry_to_dict(rank, user, float(total_score), sub_count))

    return {
        "hackathon_id": hackathon_id,
        "entries": entries,
    }
