from __future__ import annotations

from datetime import UTC, date, datetime

from sqlalchemy import select
from sqlalchemy.orm import Session, selectinload

from internship_activity_tracker.application.access import can_access_batch
from internship_activity_tracker.application.exceptions import ConflictError, ForbiddenError, NotFoundError
from internship_activity_tracker.application.serializers import deadline_improvement_reward_to_dict
from internship_activity_tracker.infrastructure.models import DeadlineImprovementReward, User

VALID_DEADLINE_TYPES = {
    "standup",
    "worklog_self_approval",
    "mentor_approval",
    "faculty_approval",
    "leave_prior_intimation",
    "hours_pacing",
}
DEFAULT_REWARD_KEY = "deadline_pattern_corrected"
DEFAULT_REWARD_LABEL = "Deadline pattern corrected"


def _normalize_deadline_type(deadline_type: str) -> str:
    normalized = deadline_type.strip().lower().replace("-", "_")
    if normalized not in VALID_DEADLINE_TYPES:
        raise ValueError(f"Unsupported deadline_type: {deadline_type}")
    return normalized


def _parse_date(value: str) -> date:
    try:
        return date.fromisoformat(value)
    except ValueError as exc:
        raise ValueError("reward period dates must use YYYY-MM-DD format") from exc


def _reward_query():
    return select(DeadlineImprovementReward).options(
        selectinload(DeadlineImprovementReward.intern),
        selectinload(DeadlineImprovementReward.batch),
        selectinload(DeadlineImprovementReward.awarder),
    )


def grant_reward(
    session: Session,
    actor: User,
    *,
    intern_id: int,
    deadline_type: str,
    reward_period_start: str,
    reward_period_end: str,
    evidence_note: str | None = None,
    reward_label: str | None = None,
) -> dict:
    if actor.role not in {"mentor", "admin"}:
        raise ForbiddenError("Only mentors and admins can grant improvement rewards.")

    intern = session.get(User, intern_id)
    if intern is None or intern.role != "intern" or intern.batch_id is None:
        raise NotFoundError("Intern not found.")
    if not can_access_batch(session, actor, intern.batch_id):
        raise ForbiddenError("You do not have access to this intern's batch.")

    normalized_deadline_type = _normalize_deadline_type(deadline_type)
    period_start = _parse_date(reward_period_start)
    period_end = _parse_date(reward_period_end)
    if period_start > period_end:
        raise ValueError("reward_period_start must be on or before reward_period_end")

    existing = session.scalar(
        select(DeadlineImprovementReward).where(
            DeadlineImprovementReward.intern_id == intern.id,
            DeadlineImprovementReward.deadline_type == normalized_deadline_type,
            DeadlineImprovementReward.reward_period_start == period_start,
            DeadlineImprovementReward.reward_period_end == period_end,
        )
    )
    if existing is not None:
        raise ConflictError("Reward already exists for this intern, deadline type, and period.")

    reward = DeadlineImprovementReward(
        intern_id=intern.id,
        batch_id=intern.batch_id,
        deadline_type=normalized_deadline_type,
        reward_key=DEFAULT_REWARD_KEY,
        reward_label=(reward_label or DEFAULT_REWARD_LABEL).strip() or DEFAULT_REWARD_LABEL,
        reward_period_start=period_start,
        reward_period_end=period_end,
        evidence_note=(evidence_note or "").strip() or None,
        awarded_by=actor.id,
        awarded_at=datetime.now(UTC),
    )
    session.add(reward)
    session.flush()
    session.refresh(reward)
    return deadline_improvement_reward_to_dict(
        session.scalar(_reward_query().where(DeadlineImprovementReward.id == reward.id)) or reward
    )


def list_rewards(
    session: Session,
    actor: User,
    *,
    intern_id: int | None = None,
    batch_id: int | None = None,
    deadline_type: str | None = None,
) -> list[dict]:
    query = _reward_query()

    if actor.role == "intern":
        query = query.where(DeadlineImprovementReward.intern_id == actor.id)
    elif actor.role == "mentor":
        allowed_batch_ids = [assignment.batch_id for assignment in actor.mentor_batches]
        if not allowed_batch_ids:
            return []
        query = query.where(DeadlineImprovementReward.batch_id.in_(allowed_batch_ids))
    elif actor.role != "admin":
        raise ForbiddenError("You do not have permission to view improvement rewards.")

    if intern_id is not None:
        query = query.where(DeadlineImprovementReward.intern_id == intern_id)
    if batch_id is not None:
        if not can_access_batch(session, actor, batch_id):
            raise ForbiddenError("You do not have access to this batch.")
        query = query.where(DeadlineImprovementReward.batch_id == batch_id)
    if deadline_type:
        query = query.where(DeadlineImprovementReward.deadline_type == _normalize_deadline_type(deadline_type))

    rows = session.scalars(query.order_by(DeadlineImprovementReward.awarded_at.desc())).all()
    return [deadline_improvement_reward_to_dict(row) for row in rows]
