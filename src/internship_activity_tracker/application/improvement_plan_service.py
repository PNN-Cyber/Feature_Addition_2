from __future__ import annotations

from datetime import datetime, timezone
from typing import Optional

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.schemas.improvement_plans import CorrectionCheckResult
from internship_activity_tracker.application.exceptions import ConflictError, ForbiddenError, NotFoundError
from internship_activity_tracker.application.serializers import (
    deadline_miss_event_to_dict,
    improvement_plan_to_dict,
)
from internship_activity_tracker.infrastructure.models import (
    DeadlineMissEvent,
    ImprovementPlan,
    User,
)


def _now() -> datetime:
    return datetime.now(timezone.utc)


def _require_mentor_or_admin(actor: User) -> None:
    if actor.role not in {"mentor", "admin"}:
        raise ForbiddenError("Only mentors and admins can manage improvement plans.")


def _can_access_user(db: Session, actor: User, target_user_id: int) -> User:
    target = db.get(User, target_user_id)
    if target is None:
        raise NotFoundError("User not found.")
    if actor.role == "admin":
        return target
    if actor.role == "mentor":
        allowed_batch_ids = {a.batch_id for a in actor.mentor_batches}
        if target.batch_id not in allowed_batch_ids:
            raise ForbiddenError("You can only manage plans for interns in your assigned batches.")
        return target
    raise ForbiddenError("Only mentors and admins can view or manage improvement plans.")


def create_improvement_plan(
    db: Session,
    actor: User,
    *,
    user_id: int,
    deadline_type: str,
    consecutive_ontime_threshold: int = 3,
) -> dict:
    _require_mentor_or_admin(actor)
    target = _can_access_user(db, actor, user_id)

    active = db.scalar(
        select(ImprovementPlan).where(
            ImprovementPlan.user_id == target.id,
            ImprovementPlan.deadline_type == deadline_type,
            ImprovementPlan.status == "active",
        )
    )
    if active is not None:
        raise ConflictError(f"An active improvement plan already exists for '{deadline_type}' on user {user_id}.")

    plan = ImprovementPlan(
        user_id=target.id,
        deadline_type=deadline_type,
        status="active",
        consecutive_ontime_threshold=consecutive_ontime_threshold,
        created_at=_now(),
    )
    db.add(plan)
    db.flush()
    return improvement_plan_to_dict(plan)


def acknowledge_plan(
    db: Session,
    actor: User,
    *,
    plan_id: int,
    acknowledged_at: Optional[datetime] = None,
) -> dict:
    _require_mentor_or_admin(actor)
    plan = db.get(ImprovementPlan, plan_id)
    if plan is None:
        raise NotFoundError("Improvement plan not found.")
    _can_access_user(db, actor, plan.user_id)

    if plan.acknowledged_at is not None:
        raise ConflictError("Plan has already been acknowledged.")
    if plan.status != "active":
        raise ConflictError(f"Plan is already '{plan.status}' — only active plans can be acknowledged.")

    plan.acknowledged_at = acknowledged_at or _now()
    db.flush()
    return improvement_plan_to_dict(plan)


def record_miss_event(
    db: Session,
    actor: User,
    *,
    user_id: int,
    deadline_type: str,
    missed_at: Optional[datetime] = None,
) -> dict:
    _require_mentor_or_admin(actor)
    _can_access_user(db, actor, user_id)

    event = DeadlineMissEvent(
        user_id=user_id,
        deadline_type=deadline_type,
        missed_at=missed_at or _now(),
    )
    db.add(event)
    db.flush()
    return deadline_miss_event_to_dict(event)


def check_for_correction(
    db: Session,
    actor: User,
    *,
    plan_id: int,
) -> CorrectionCheckResult:
    _require_mentor_or_admin(actor)
    plan = db.get(ImprovementPlan, plan_id)
    if plan is None:
        raise NotFoundError("Improvement plan not found.")
    _can_access_user(db, actor, plan.user_id)

    if plan.status != "active":
        if plan.status == "corrected":
            return CorrectionCheckResult(
                plan_id=plan.id,
                user_id=plan.user_id,
                deadline_type=plan.deadline_type,
                was_corrected=True,
                consecutive_ontime_count=plan.consecutive_ontime_count_at_resolution or 0,
                message=f"Plan was already corrected on {plan.corrected_at}.",
            )
        return CorrectionCheckResult(
            plan_id=plan.id,
            user_id=plan.user_id,
            deadline_type=plan.deadline_type,
            was_corrected=False,
            consecutive_ontime_count=0,
            message=f"Plan is '{plan.status}' — cannot check for correction.",
        )

    if plan.acknowledged_at is None:
        return CorrectionCheckResult(
            plan_id=plan.id,
            user_id=plan.user_id,
            deadline_type=plan.deadline_type,
            was_corrected=False,
            consecutive_ontime_count=0,
            message="Plan has not been acknowledged yet. Correction check requires acknowledgment.",
        )

    miss_events = db.scalars(
        select(DeadlineMissEvent)
        .where(
            DeadlineMissEvent.user_id == plan.user_id,
            DeadlineMissEvent.deadline_type == plan.deadline_type,
            DeadlineMissEvent.missed_at >= plan.acknowledged_at,
        )
        .order_by(DeadlineMissEvent.missed_at)
    ).all()

    ontime_streak = 0
    for event in miss_events:
        if event.was_ontime_next is True or event.was_ontime_next is None:
            ontime_streak = 0
        else:
            ontime_streak += 1

    threshold = plan.consecutive_ontime_threshold

    if ontime_streak >= threshold:
        plan.status = "corrected"
        plan.corrected_at = _now()
        plan.consecutive_ontime_count_at_resolution = ontime_streak
        db.flush()

        return CorrectionCheckResult(
            plan_id=plan.id,
            user_id=plan.user_id,
            deadline_type=plan.deadline_type,
            was_corrected=True,
            consecutive_ontime_count=ontime_streak,
            message=f"Plan corrected! Intern showed {ontime_streak} consecutive on-time completions.",
        )

    return CorrectionCheckResult(
        plan_id=plan.id,
        user_id=plan.user_id,
        deadline_type=plan.deadline_type,
        was_corrected=False,
        consecutive_ontime_count=ontime_streak,
        message=f"Intern has {ontime_streak} consecutive on-time completions, need {threshold}.",
    )


def get_plans(
    db: Session,
    actor: User,
    *,
    user_id: Optional[int] = None,
    status: Optional[str] = None,
) -> list[dict]:
    query = select(ImprovementPlan)

    if actor.role != "admin":
        if actor.role == "mentor":
            allowed_batch_ids = {a.batch_id for a in actor.mentor_batches}
            interns_query = select(User.id).where(User.batch_id.in_(allowed_batch_ids))
            intern_ids = [row[0] for row in db.execute(interns_query).all()]
            query = query.where(ImprovementPlan.user_id.in_(intern_ids))
            if user_id is not None:
                if user_id not in intern_ids:
                    raise ForbiddenError("You can only view plans for interns in your assigned batches.")
                query = query.where(ImprovementPlan.user_id == user_id)
        else:
            if user_id is not None and user_id != actor.id:
                raise ForbiddenError("You can only view your own plans.")
            query = query.where(ImprovementPlan.user_id == actor.id)
    elif user_id is not None:
        query = query.where(ImprovementPlan.user_id == user_id)

    if status is not None:
        query = query.where(ImprovementPlan.status == status)

    query = query.order_by(ImprovementPlan.created_at.desc())
    rows = db.scalars(query).all()
    return [improvement_plan_to_dict(r) for r in rows]


def get_miss_events(
    db: Session,
    actor: User,
    *,
    user_id: Optional[int] = None,
    deadline_type: Optional[str] = None,
) -> list[dict]:
    query = select(DeadlineMissEvent)

    if actor.role != "admin":
        if actor.role == "mentor":
            allowed_batch_ids = {a.batch_id for a in actor.mentor_batches}
            interns_query = select(User.id).where(User.batch_id.in_(allowed_batch_ids))
            intern_ids = [row[0] for row in db.execute(interns_query).all()]
            query = query.where(DeadlineMissEvent.user_id.in_(intern_ids))
        else:
            query = query.where(DeadlineMissEvent.user_id == actor.id)

    if user_id is not None:
        query = query.where(DeadlineMissEvent.user_id == user_id)
    if deadline_type is not None:
        query = query.where(DeadlineMissEvent.deadline_type == deadline_type)

    query = query.order_by(DeadlineMissEvent.missed_at.desc())
    rows = db.scalars(query).all()
    return [deadline_miss_event_to_dict(r) for r in rows]
