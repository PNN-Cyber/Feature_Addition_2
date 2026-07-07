from __future__ import annotations

from datetime import datetime

from sqlalchemy import select
from sqlalchemy.orm import Session

from internship_activity_tracker.application.exceptions import ForbiddenError, NotFoundError
from internship_activity_tracker.application.serializers import corroboration_flag_to_dict
from internship_activity_tracker.infrastructure.models import CorroborationFlag, User, WorkLog
from internship_activity_tracker.services.weekly_performance.aggregator import aggregate_intern_data


def run_worklog_activity_mismatch_check(session: Session, user_id: int, gl_client) -> list[dict]:
    """
    Scans the intern's non-draft worklogs and matches them against GitLab activity.
    Generates corroboration flags if discrepancies are found.
    """
    intern = session.get(User, user_id)
    if intern is None or intern.role != "intern":
        return []

    # Get all approved/submitted worklogs for this user
    worklogs = session.scalars(
        select(WorkLog)
        .where(WorkLog.user_id == user_id, WorkLog.status != "draft")
        .order_by(WorkLog.log_date.asc())
    ).all()

    if not worklogs:
        return []

    min_date = worklogs[0].log_date
    max_date = worklogs[-1].log_date

    gitlab_username = (intern.gitlab_username or "").strip()
    if not gitlab_username:
        return []

    try:
        activity = aggregate_intern_data(
            gl_client=gl_client,
            gitlab_username=gitlab_username,
            corpus_uid=intern.corpus_username,
            intern_name=intern.name or intern.gitlab_username,
            start_date=min_date,
            end_date=max_date,
            global_username=intern.global_username,
            global_email=intern.global_email,
        )
    except Exception:
        # Skip generating flags if GitLab is unreachable/erroring to avoid false positives
        return []

    technical_keywords = {"fix", "bug", "feature", "implement", "add", "refactor", "migration", "code", "test", "mr", "issue", "merge"}

    for worklog in worklogs:
        date_str = str(worklog.log_date)
        day_data = activity.daily_data.get(date_str)
        
        mrs = 0
        issues = 0
        commits = 0
        if day_data and "gitlab" in day_data:
            gitlab_info = day_data["gitlab"]
            mrs = gitlab_info.get("mrs", 0)
            issues = gitlab_info.get("issues", 0)
            commits = gitlab_info.get("commits", 0)

        hours_spent = float(worklog.hours_spent) if worklog.hours_spent is not None else 0.0
        summary_lower = (worklog.summary or "").lower()

        is_short = len(summary_lower.strip()) < 20
        has_zero_activity = (commits == 0 and mrs == 0 and issues == 0)
        is_significant_hours_no_act = (hours_spent > 2.0 and has_zero_activity)
        has_tech_keywords = any(kw in summary_lower for kw in technical_keywords)
        is_tech_desc_no_act = (hours_spent > 0 and has_tech_keywords and has_zero_activity)

        mismatch_reason = None
        related_param = None

        if is_short:
            mismatch_reason = f"Worklog summary on {date_str} is too short/vague (< 20 chars): '{worklog.summary}'."
            related_param = "writes_effectively"
        elif is_significant_hours_no_act:
            mismatch_reason = f"Logged significant hours ({hours_spent} hrs) on {date_str} but has no matching GitLab commits, MRs, or issues."
            related_param = "performs_dependably"
        elif is_tech_desc_no_act:
            mismatch_reason = f"Described technical work ('{worklog.summary}') on {date_str} but has zero GitLab activity (commits, MRs, or issues)."
            related_param = "accepts_responsibility"

        if mismatch_reason and related_param:
            existing_flag = session.scalar(
                select(CorroborationFlag).where(
                    CorroborationFlag.user_id == user_id,
                    CorroborationFlag.check_type == "worklog_activity_mismatch",
                    CorroborationFlag.details.like(f"%{date_str}%")
                )
            )
            if existing_flag is None:
                new_flag = CorroborationFlag(
                    user_id=user_id,
                    check_type="worklog_activity_mismatch",
                    related_parameter_key=related_param,
                    resolved=False,
                    details=f"Date: {date_str} | {mismatch_reason}"
                )
                session.add(new_flag)

    session.flush()
    flags = session.scalars(
        select(CorroborationFlag)
        .where(CorroborationFlag.user_id == user_id)
        .order_by(CorroborationFlag.created_at.desc())
    ).all()
    return [corroboration_flag_to_dict(flag) for flag in flags]


def resolve_corroboration_flag(session: Session, actor: User, flag_id: int, resolution_note: str | None = None) -> dict:
    """
    Allows a mentor or admin to dismiss/resolve a corroboration flag with an optional note.
    """
    if actor.role not in {"mentor", "admin"}:
        raise ForbiddenError("Only mentors and admins can resolve corroboration flags.")

    flag = session.get(CorroborationFlag, flag_id)
    if flag is None:
        raise NotFoundError("Corroboration flag not found.")

    flag.resolved = True
    flag.resolution_note = resolution_note.strip() if resolution_note else None
    flag.updated_at = datetime.now()
    session.flush()

    return corroboration_flag_to_dict(flag)


def get_active_flags_for_user(session: Session, user_id: int) -> list[dict]:
    """
    Fetches all active (unresolved) corroboration flags for the given user.
    """
    flags = session.scalars(
        select(CorroborationFlag)
        .where(CorroborationFlag.user_id == user_id, CorroborationFlag.resolved.is_(False))
        .order_by(CorroborationFlag.created_at.desc())
    ).all()
    return [corroboration_flag_to_dict(flag) for flag in flags]
