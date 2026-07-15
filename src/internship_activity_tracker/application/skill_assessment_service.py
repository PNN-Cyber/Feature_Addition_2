"""
Baseline vs. end-of-internship skill-level comparison.

This service captures a two-phase, timestamped self-assessment of an intern's
skills — a ``baseline`` near internship kickoff and a ``final`` near
completion — so *growth* over the internship can be measured, not just a
current snapshot.

Design notes
────────────
• Proficiency reuses the same scale as the current-skills vocabulary:
  beginner / intermediate / advanced / expert.
• A phase's assessment is IMMUTABLE once submitted: re-submitting a phase that
  already has any ratings is rejected (matches the one-time "before"/"after"
  bookend nature; a correction mechanism is out of scope).
• This is explicitly SELF-assessed — it is the intern's own growth narrative
  and is not an objective/graded evaluation.
• Hard date/stage gating of the ``final`` phase (e.g. tied to the seminar/viva
  or post-internship feedback) is a product decision left open by the issue,
  so it is intentionally not enforced here.
"""

from __future__ import annotations

from datetime import datetime, timezone

from sqlalchemy import select
from sqlalchemy.orm import Session

from internship_activity_tracker.application.access import can_access_batch
from internship_activity_tracker.application.exceptions import AppError, ConflictError, ForbiddenError, NotFoundError
from internship_activity_tracker.application.serializers import skill_assessment_to_dict
from internship_activity_tracker.infrastructure.models import SkillAssessment, User

# Same scale as the current-skills vocabulary, ordered weakest → strongest.
PROFICIENCY_LEVELS: tuple[str, ...] = ("beginner", "intermediate", "advanced", "expert")
_PROFICIENCY_RANK: dict[str, int] = {level: rank for rank, level in enumerate(PROFICIENCY_LEVELS, start=1)}

VALID_PHASES: tuple[str, ...] = ("baseline", "final")

_MAX_SKILL_NAME_LENGTH = 100


def _now() -> datetime:
    """Naive UTC timestamp matching the naive ``DateTime`` column."""
    return datetime.now(timezone.utc).replace(tzinfo=None)


def _normalize_phase(phase: str) -> str:
    phase = (phase or "").strip().lower()
    if phase not in VALID_PHASES:
        raise AppError(f"Invalid phase '{phase}'. Must be one of: {', '.join(VALID_PHASES)}.")
    return phase


def _normalize_proficiency(proficiency: str) -> str:
    proficiency = (proficiency or "").strip().lower()
    if proficiency not in _PROFICIENCY_RANK:
        raise AppError(f"Invalid proficiency '{proficiency}'. Must be one of: {', '.join(PROFICIENCY_LEVELS)}.")
    return proficiency


def _can_view_assessments(session: Session, actor: User, target_user_id: int) -> bool:
    """Growth is visible to the intern (self), their mentor, and an admin (Incharge)."""
    if actor.id == target_user_id:
        return True
    if actor.role == "admin":
        return True
    if actor.role == "mentor":
        target = session.get(User, target_user_id)
        if target is None or target.batch_id is None:
            return False
        return can_access_batch(session, actor, target.batch_id)
    return False


def submit_phase_assessment(
    session: Session,
    actor: User,
    phase: str,
    ratings: list[dict],
    user_id: int | None = None,
) -> list[dict]:
    """Submit a whole phase's self-assessment as one immutable unit.

    ``ratings`` is a list of ``{"skill_name": str, "proficiency": str}`` dicts.
    The intern submits their own assessment; an admin may submit on behalf of an
    intern. Once any rating exists for the ``(user_id, phase)`` pair the phase is
    locked and re-submission is rejected.
    """
    phase = _normalize_phase(phase)

    target_id = actor.id if user_id is None else user_id
    if target_id != actor.id and actor.role != "admin":
        raise ForbiddenError("You can only submit your own skill assessment.")

    target = session.get(User, target_id)
    if target is None:
        raise NotFoundError(f"User {target_id} not found.")

    if not ratings:
        raise AppError("At least one skill rating is required.")

    # Validate + dedupe skills within the payload (case-insensitive on name).
    normalized: dict[str, str] = {}
    display_names: dict[str, str] = {}
    for rating in ratings:
        raw_name = (rating.get("skill_name") or "").strip()
        if not raw_name:
            raise AppError("Skill name cannot be empty.")
        if len(raw_name) > _MAX_SKILL_NAME_LENGTH:
            raise AppError(f"Skill name cannot exceed {_MAX_SKILL_NAME_LENGTH} characters.")
        proficiency = _normalize_proficiency(rating.get("proficiency", ""))
        key = raw_name.lower()
        if key in normalized:
            raise AppError(f"Duplicate skill '{raw_name}' in submission.")
        normalized[key] = proficiency
        display_names[key] = raw_name

    # Immutability: a phase can only be submitted once.
    existing = session.scalar(
        select(SkillAssessment).where(
            SkillAssessment.user_id == target_id,
            SkillAssessment.phase == phase,
        )
    )
    if existing is not None:
        raise ConflictError(f"The {phase} assessment has already been submitted and cannot be changed.")

    assessed_at = _now()
    rows: list[SkillAssessment] = []
    for key, proficiency in normalized.items():
        row = SkillAssessment(
            user_id=target_id,
            skill_name=display_names[key],
            proficiency=proficiency,
            phase=phase,
            assessed_at=assessed_at,
        )
        session.add(row)
        rows.append(row)
    session.flush()

    rows.sort(key=lambda r: r.skill_name.lower())
    return [skill_assessment_to_dict(r) for r in rows]


def list_assessments(
    session: Session,
    actor: User,
    user_id: int,
    phase: str | None = None,
) -> list[dict]:
    """List a user's raw skill assessments, optionally filtered to one phase."""
    if not _can_view_assessments(session, actor, user_id):
        raise ForbiddenError("You do not have permission to view these skill assessments.")

    query = select(SkillAssessment).where(SkillAssessment.user_id == user_id)
    if phase is not None:
        query = query.where(SkillAssessment.phase == _normalize_phase(phase))
    query = query.order_by(SkillAssessment.phase, SkillAssessment.skill_name)

    rows = session.scalars(query).all()
    return [skill_assessment_to_dict(r) for r in rows]


def compute_skill_growth(session: Session, actor: User, user_id: int) -> dict:
    """Compare baseline vs. final proficiency per skill and summarise growth.

    Returns a per-skill delta (baseline level → final level) plus an overall
    summary counting skills improved / unchanged / declined / newly added.
    Visible to the intern, their mentor, and an admin (Incharge).
    """
    if not _can_view_assessments(session, actor, user_id):
        raise ForbiddenError("You do not have permission to view this growth comparison.")

    if session.get(User, user_id) is None:
        raise NotFoundError(f"User {user_id} not found.")

    rows = session.scalars(select(SkillAssessment).where(SkillAssessment.user_id == user_id)).all()

    baseline: dict[str, str] = {}
    final: dict[str, str] = {}
    display: dict[str, str] = {}
    for row in rows:
        key = row.skill_name.lower()
        display.setdefault(key, row.skill_name)
        if row.phase == "baseline":
            baseline[key] = row.proficiency
        elif row.phase == "final":
            final[key] = row.proficiency

    summary = {"improved": 0, "unchanged": 0, "declined": 0, "newly_added": 0, "baseline_only": 0}
    skills: list[dict] = []

    for key in sorted(display):
        base_level = baseline.get(key)
        final_level = final.get(key)
        base_rank = _PROFICIENCY_RANK.get(base_level) if base_level else None
        final_rank = _PROFICIENCY_RANK.get(final_level) if final_level else None

        if base_level is None and final_level is not None:
            status = "newly_added"
            delta = None
        elif base_level is not None and final_level is None:
            status = "baseline_only"
            delta = None
        else:
            # both present
            delta = final_rank - base_rank  # type: ignore[operator]
            if delta > 0:
                status = "improved"
            elif delta < 0:
                status = "declined"
            else:
                status = "unchanged"

        summary[status] += 1
        skills.append(
            {
                "skill_name": display[key],
                "baseline": base_level,
                "final": final_level,
                "delta": delta,
                "status": status,
            }
        )

    summary["total_skills"] = len(skills)
    has_baseline = bool(baseline)
    has_final = bool(final)

    return {
        "user_id": user_id,
        "has_baseline": has_baseline,
        "has_final": has_final,
        "skills": skills,
        "summary": summary,
    }
