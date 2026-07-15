from __future__ import annotations

from datetime import datetime, timezone

from sqlalchemy import select
from sqlalchemy.orm import Session

from internship_activity_tracker.application.exceptions import ConflictError, ForbiddenError, NotFoundError
from internship_activity_tracker.infrastructure.models import SkillAssessment, User

_PROFICIENCY_ORDER = {
    "beginner": 1,
    "intermediate": 2,
    "advanced": 3,
    "expert": 4,
}

_VALID_PHASES = {"baseline", "final"}


def _get_user(session: Session, user_id: int) -> User:
    user = session.get(User, user_id)
    if user is None:
        raise NotFoundError("User not found.")
    return user


def _check_phase_immutable(session: Session, user_id: int, skill_name: str, phase: str) -> None:
    existing = session.scalar(
        select(SkillAssessment).where(
            SkillAssessment.user_id == user_id,
            SkillAssessment.skill_name == skill_name,
            SkillAssessment.phase == phase,
        )
    )
    if existing is not None:
        raise ConflictError(
            f"Skill '{skill_name}' already has a {phase} assessment. Assessments are immutable once submitted."
        )


def submit_assessment(
    session: Session,
    actor: User,
    user_id: int,
    skill_name: str,
    proficiency: str,
    phase: str,
) -> dict:
    """Submit a single skill assessment for a given phase.

    The actor must be either the intern themselves or an admin/mentor.
    Once submitted, a phase assessment for a given skill is immutable.
    """
    if phase not in _VALID_PHASES:
        raise ValueError(f"Invalid phase '{phase}'. Must be one of {_VALID_PHASES}.")

    if proficiency not in _PROFICIENCY_ORDER:
        raise ValueError(f"Invalid proficiency '{proficiency}'. Must be one of {set(_PROFICIENCY_ORDER)}.")

    target_user = _get_user(session, user_id)

    # Permission check: self, mentor, or admin
    if actor.id != target_user.id and actor.role not in {"mentor", "admin"}:
        raise ForbiddenError("You can only submit assessments for yourself.")

    # Immutability check
    _check_phase_immutable(session, user_id, skill_name, phase)

    assessment = SkillAssessment(
        user_id=user_id,
        skill_name=skill_name.strip(),
        proficiency=proficiency,
        phase=phase,
        assessed_at=datetime.now(timezone.utc),
    )
    session.add(assessment)
    session.flush()

    return _assessment_to_dict(assessment)


def submit_assessments_bulk(
    session: Session,
    actor: User,
    user_id: int,
    assessments: list[dict],
    phase: str,
) -> list[dict]:
    """Submit multiple skill assessments for a given phase in one call."""
    results: list[dict] = []
    for item in assessments:
        result = submit_assessment(
            session,
            actor,
            user_id,
            skill_name=item["skill_name"],
            proficiency=item["proficiency"],
            phase=phase,
        )
        results.append(result)
    return results


def get_assessments(
    session: Session,
    actor: User,
    user_id: int,
    *,
    phase: str | None = None,
) -> list[dict]:
    """Retrieve skill assessments for a user, optionally filtered by phase."""
    target_user = _get_user(session, user_id)

    # Permission check
    if actor.id != target_user.id and actor.role not in {"mentor", "admin"}:
        raise ForbiddenError("You do not have access to these assessments.")

    query = (
        select(SkillAssessment)
        .where(SkillAssessment.user_id == user_id)
        .order_by(SkillAssessment.skill_name, SkillAssessment.phase)
    )
    if phase is not None:
        if phase not in _VALID_PHASES:
            raise ValueError(f"Invalid phase '{phase}'.")
        query = query.where(SkillAssessment.phase == phase)

    rows = session.scalars(query).all()
    return [_assessment_to_dict(r) for r in rows]


def compute_skill_growth(
    session: Session,
    actor: User,
    user_id: int,
) -> dict:
    """Compute per-skill baseline → final delta and an overall growth summary.

    Returns a dict with:
        - ``user_id``
        - ``per_skill`` — list of ``SkillDelta`` dicts
        - ``summary`` — ``SkillGrowthSummary`` dict
    """
    target_user = _get_user(session, user_id)

    # Permission check
    if actor.id != target_user.id and actor.role not in {"mentor", "admin"}:
        raise ForbiddenError("You do not have access to this data.")

    rows = session.scalars(
        select(SkillAssessment)
        .where(SkillAssessment.user_id == user_id)
        .order_by(SkillAssessment.skill_name, SkillAssessment.phase)
    ).all()

    # Group by skill_name
    by_skill: dict[str, dict[str, str]] = {}
    for row in rows:
        by_skill.setdefault(row.skill_name, {})[row.phase] = row.proficiency

    per_skill: list[dict] = []
    improved = 0
    unchanged = 0
    newly_added_in_final = 0
    not_assessed_in_final = 0

    for skill_name, phases in sorted(by_skill.items()):
        baseline = phases.get("baseline")
        final = phases.get("final")
        entry: dict = {
            "skill_name": skill_name,
            "baseline": baseline,
            "final": final,
            "delta": None,
        }
        if baseline and final:
            delta = _PROFICIENCY_ORDER[final] - _PROFICIENCY_ORDER[baseline]
            entry["delta"] = delta
            if delta > 0:
                improved += 1
            elif delta == 0:
                unchanged += 1
        elif final and not baseline:
            newly_added_in_final += 1
        elif baseline and not final:
            not_assessed_in_final += 1

        per_skill.append(entry)

    return {
        "user_id": user_id,
        "per_skill": per_skill,
        "summary": {
            "improved": improved,
            "unchanged": unchanged,
            "newly_added_in_final": newly_added_in_final,
            "not_assessed_in_final": not_assessed_in_final,
        },
    }


def _assessment_to_dict(assessment: SkillAssessment) -> dict:
    return {
        "id": assessment.id,
        "user_id": assessment.user_id,
        "skill_name": assessment.skill_name,
        "proficiency": assessment.proficiency,
        "phase": assessment.phase,
        "assessed_at": assessment.assessed_at,
    }
