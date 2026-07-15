from __future__ import annotations

import logging
from datetime import date, datetime, timezone
from typing import Optional

from sqlalchemy import select
from sqlalchemy.orm import Session, selectinload

from internship_activity_tracker.application.access import can_access_batch, mentor_batch_ids
from internship_activity_tracker.application.exceptions import AppError, ForbiddenError, NotFoundError
from internship_activity_tracker.application.standup_service import verify_user_standup
from internship_activity_tracker.infrastructure.models import CorroborationFlag, User
from internship_activity_tracker.services.weekly_performance.aggregator import aggregate_intern_data

logger = logging.getLogger(__name__)


def create_corroboration_flag(
    session: Session,
    user_id: int,
    check_type: str,
    related_parameter_key: str,
    flagged_date: date,
) -> CorroborationFlag:
    """
    Create a corroboration flag with validation checks.
    """
    if check_type not in {"standup_without_activity", "activity_without_standup"}:
        raise AppError(f"Invalid check_type: {check_type}", status_code=400)

    allowed_keys = {
        "is_punctual",
        "communicates_well",
        "produces_high_quality_work",
        "uses_time_effectively",
    }
    if related_parameter_key not in allowed_keys:
        raise AppError(f"Invalid related_parameter_key: {related_parameter_key}", status_code=400)

    stmt = select(CorroborationFlag).where(
        CorroborationFlag.user_id == user_id,
        CorroborationFlag.flagged_date == flagged_date,
        CorroborationFlag.check_type == check_type,
    )
    flag = session.execute(stmt).scalar_one_or_none()
    if not flag:
        flag = CorroborationFlag(
            user_id=user_id,
            check_type=check_type,
            related_parameter_key=related_parameter_key,
            flagged_date=flagged_date,
            resolved=False,
        )
        session.add(flag)
        session.flush()
    return flag


def run_standup_activity_check(
    session: Session,
    gl_client,
    corpus_token: str,
    actor: User,
    user: User,
    check_date: date,
) -> Optional[CorroborationFlag]:
    """
    Run corroboration check standup_without_activity for a given user and date.
    Returns the created/updated CorroborationFlag if flagged, else None.
    """
    date_str = check_date.isoformat()

    # 1. Check standup submission
    standup_res = verify_user_standup(
        session=session,
        actor=actor,
        corpus_token=corpus_token,
        corpus_username=user.corpus_username,
        date_key=date_str,
    )
    standup_submitted = standup_res.get("status") == "COMPLETED" or standup_res.get("valid_count", 0) > 0

    if not standup_submitted:
        return None

    # 2. Check GitLab activity
    activity = aggregate_intern_data(
        gl_client=gl_client,
        gitlab_username=user.gitlab_username or "",
        corpus_uid=user.corpus_username,
        intern_name=user.name,
        start_date=check_date,
        end_date=check_date,
    )
    daily = activity.daily_data.get(date_str)
    has_activity = False
    if daily:
        gitlab_data = daily.get("gitlab", {})
        commits = gitlab_data.get("commits", 0)
        mrs = gitlab_data.get("mrs", 0)
        issues = gitlab_data.get("issues", 0)
        time_spent = gitlab_data.get("time_spent_seconds", 0)
        if commits > 0 or mrs > 0 or issues > 0 or time_spent > 0:
            has_activity = True

    if standup_submitted and not has_activity:
        return create_corroboration_flag(
            session=session,
            user_id=user.id,
            check_type="standup_without_activity",
            related_parameter_key="uses_time_effectively",
            flagged_date=check_date,
        )

    return None


def run_activity_without_standup_check(
    session: Session,
    gl_client,
    corpus_token: str,
    actor: User,
    user: User,
    check_date: date,
) -> Optional[CorroborationFlag]:
    """
    Run corroboration check activity_without_standup for a given user and date.
    Returns the created/updated CorroborationFlag if flagged, else None.
    """
    date_str = check_date.isoformat()

    # 1. Check GitLab activity
    activity = aggregate_intern_data(
        gl_client=gl_client,
        gitlab_username=user.gitlab_username or "",
        corpus_uid=user.corpus_username,
        intern_name=user.name,
        start_date=check_date,
        end_date=check_date,
    )
    daily = activity.daily_data.get(date_str)
    has_activity = False
    if daily:
        gitlab_data = daily.get("gitlab", {})
        commits = gitlab_data.get("commits", 0)
        mrs = gitlab_data.get("mrs", 0)
        issues = gitlab_data.get("issues", 0)
        time_spent = gitlab_data.get("time_spent_seconds", 0)
        if commits > 0 or mrs > 0 or issues > 0 or time_spent > 0:
            has_activity = True

    if not has_activity:
        return None

    # 2. Check standup submission
    standup_res = verify_user_standup(
        session=session,
        actor=actor,
        corpus_token=corpus_token,
        corpus_username=user.corpus_username,
        date_key=date_str,
    )
    standup_submitted = standup_res.get("status") == "COMPLETED" or standup_res.get("valid_count", 0) > 0

    if has_activity and not standup_submitted:
        # related_parameter_key is set to "is_punctual" because failing to report a daily standup
        # while actively working is considered a breach of daily reporting punctuality/consistency.
        return create_corroboration_flag(
            session=session,
            user_id=user.id,
            check_type="activity_without_standup",
            related_parameter_key="is_punctual",
            flagged_date=check_date,
        )

    return None


def get_corroboration_flags(
    session: Session,
    actor: User,
    user_id: Optional[int] = None,
) -> list[CorroborationFlag]:
    """
    Get corroboration flags for scoped interns.
    """
    if actor.role not in ("mentor", "admin"):
        raise ForbiddenError("Only mentors and admins can view corroboration flags.")

    stmt = select(CorroborationFlag).options(selectinload(CorroborationFlag.user))

    if actor.role == "mentor":
        bids = mentor_batch_ids(session, actor)
        if not bids:
            return []
        stmt = stmt.join(User, CorroborationFlag.user_id == User.id).where(User.batch_id.in_(bids))

    if user_id is not None:
        stmt = stmt.where(CorroborationFlag.user_id == user_id)

    stmt = stmt.order_by(CorroborationFlag.flagged_date.desc(), CorroborationFlag.created_at.desc())
    return list(session.execute(stmt).scalars().all())


def resolve_flag(
    session: Session,
    actor: User,
    flag_id: int,
    note: str,
) -> CorroborationFlag:
    """
    Resolve/dismiss a corroboration flag with a note.
    """
    if actor.role not in ("mentor", "admin"):
        raise ForbiddenError("Only mentors and admins can resolve corroboration flags.")

    stmt = select(CorroborationFlag).where(CorroborationFlag.id == flag_id)
    flag = session.execute(stmt).scalar_one_or_none()
    if not flag:
        raise NotFoundError("Corroboration flag not found.")

    target_user = session.get(User, flag.user_id)
    if not target_user:
        raise NotFoundError("Intern associated with flag not found.")

    if actor.role == "mentor":
        if target_user.batch_id is None or not can_access_batch(session, actor, target_user.batch_id):
            raise ForbiddenError("You do not have access to this intern's batch.")

    flag.resolved = True
    flag.resolution_note = note
    flag.resolved_by = actor.id
    flag.resolved_at = datetime.now(timezone.utc).replace(tzinfo=None)
    session.flush()
    return flag
