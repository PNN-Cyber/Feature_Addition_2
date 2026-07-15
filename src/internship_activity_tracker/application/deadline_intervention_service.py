from __future__ import annotations

from datetime import UTC, datetime

from sqlalchemy import select
from sqlalchemy.orm import Session, selectinload

from internship_activity_tracker.application.access import can_access_batch
from internship_activity_tracker.application.exceptions import ConflictError, ForbiddenError, NotFoundError
from internship_activity_tracker.application.serializers import deadline_intervention_to_dict
from internship_activity_tracker.infrastructure.models import DeadlineIntervention, User

OPEN_STATUSES = {"open", "acknowledged"}
VALID_DEADLINE_TYPES = {
    "standup",
    "worklog_self_approval",
    "mentor_approval",
    "faculty_approval",
    "leave_prior_intimation",
    "hours_pacing",
}


def _now() -> datetime:
    return datetime.now(UTC)


def _normalize_deadline_type(deadline_type: str) -> str:
    normalized = deadline_type.strip().lower().replace("-", "_")
    if normalized not in VALID_DEADLINE_TYPES:
        raise ValueError(f"Unsupported deadline_type: {deadline_type}")
    return normalized


def _load_intervention(session: Session, intervention_id: int) -> DeadlineIntervention:
    intervention = session.scalar(
        select(DeadlineIntervention)
        .options(
            selectinload(DeadlineIntervention.intern),
            selectinload(DeadlineIntervention.batch),
            selectinload(DeadlineIntervention.creator),
        )
        .where(DeadlineIntervention.id == intervention_id)
    )
    if intervention is None:
        raise NotFoundError("Deadline intervention not found.")
    return intervention


def _ensure_can_manage_intervention(session: Session, actor: User, intervention: DeadlineIntervention) -> None:
    if actor.role == "admin":
        return
    if actor.role == "mentor" and can_access_batch(session, actor, intervention.batch_id):
        return
    raise ForbiddenError("You do not have permission to manage this intervention.")


def create_intervention(
    session: Session,
    actor: User,
    *,
    intern_id: int,
    deadline_type: str,
    reason: str,
) -> dict:
    if actor.role not in {"mentor", "admin"}:
        raise ForbiddenError("Only mentors and admins can create deadline interventions.")

    intern = session.get(User, intern_id)
    if intern is None or intern.role != "intern" or intern.batch_id is None:
        raise NotFoundError("Intern not found.")
    if not can_access_batch(session, actor, intern.batch_id):
        raise ForbiddenError("You do not have access to this intern's batch.")

    normalized_deadline_type = _normalize_deadline_type(deadline_type)
    trimmed_reason = reason.strip()
    if not trimmed_reason:
        raise ValueError("reason is required")

    existing = session.scalar(
        select(DeadlineIntervention).where(
            DeadlineIntervention.intern_id == intern.id,
            DeadlineIntervention.deadline_type == normalized_deadline_type,
            DeadlineIntervention.status.in_(OPEN_STATUSES),
        )
    )
    if existing is not None:
        raise ConflictError("An open intervention already exists for this intern and deadline type.")

    now = _now()
    intervention = DeadlineIntervention(
        intern_id=intern.id,
        batch_id=intern.batch_id,
        deadline_type=normalized_deadline_type,
        reason=trimmed_reason,
        status="open",
        created_by=actor.id,
        created_at=now,
        updated_at=now,
    )
    session.add(intervention)
    session.flush()
    session.refresh(intervention)
    return deadline_intervention_to_dict(_load_intervention(session, intervention.id))


def list_interventions(
    session: Session,
    actor: User,
    *,
    status: str | None = None,
    intern_id: int | None = None,
    batch_id: int | None = None,
) -> list[dict]:
    query = select(DeadlineIntervention).options(
        selectinload(DeadlineIntervention.intern),
        selectinload(DeadlineIntervention.batch),
        selectinload(DeadlineIntervention.creator),
    )

    if actor.role == "intern":
        query = query.where(DeadlineIntervention.intern_id == actor.id)
    elif actor.role == "mentor":
        allowed_batch_ids = [assignment.batch_id for assignment in actor.mentor_batches]
        if not allowed_batch_ids:
            return []
        query = query.where(DeadlineIntervention.batch_id.in_(allowed_batch_ids))
    elif actor.role != "admin":
        raise ForbiddenError("You do not have permission to view deadline interventions.")

    if status:
        query = query.where(DeadlineIntervention.status == status.strip().lower())
    if intern_id is not None:
        query = query.where(DeadlineIntervention.intern_id == intern_id)
    if batch_id is not None:
        if not can_access_batch(session, actor, batch_id):
            raise ForbiddenError("You do not have access to this batch.")
        query = query.where(DeadlineIntervention.batch_id == batch_id)

    rows = session.scalars(query.order_by(DeadlineIntervention.updated_at.desc())).all()
    return [deadline_intervention_to_dict(row) for row in rows]


def acknowledge_intervention(session: Session, actor: User, intervention_id: int) -> dict:
    intervention = _load_intervention(session, intervention_id)
    if actor.id != intervention.intern_id:
        raise ForbiddenError("Only the assigned intern can acknowledge this intervention.")
    if intervention.status == "resolved":
        raise ConflictError("Resolved interventions cannot be acknowledged.")

    now = _now()
    intervention.status = "acknowledged"
    intervention.acknowledged_at = now
    intervention.updated_at = now
    session.flush()
    session.refresh(intervention)
    return deadline_intervention_to_dict(_load_intervention(session, intervention.id))


def resolve_intervention(
    session: Session, actor: User, intervention_id: int, resolution_note: str | None = None
) -> dict:
    intervention = _load_intervention(session, intervention_id)
    _ensure_can_manage_intervention(session, actor, intervention)
    if intervention.status == "resolved":
        raise ConflictError("Intervention is already resolved.")

    now = _now()
    intervention.status = "resolved"
    intervention.resolved_at = now
    intervention.resolution_note = (resolution_note or "").strip() or None
    intervention.updated_at = now
    session.flush()
    session.refresh(intervention)
    return deadline_intervention_to_dict(_load_intervention(session, intervention.id))
