from __future__ import annotations

from datetime import datetime, timezone
from typing import Optional

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.schemas.skills import PROFICIENCY_LABELS, SkillDelta, SkillGrowthResponse
from internship_activity_tracker.application.exceptions import ConflictError, ForbiddenError, NotFoundError
from internship_activity_tracker.application.serializers import skill_assessment_to_dict
from internship_activity_tracker.infrastructure.models import SkillAssessment, User


def _now() -> datetime:
    return datetime.now(timezone.utc)


def _resolve_assessor(db: Session, actor: User) -> User:
    if actor.role not in {"mentor", "admin"}:
        raise ForbiddenError("Only mentors and admins can submit skill assessments.")
    return actor


def _can_access_user(db: Session, actor: User, target_user_id: int) -> User:
    target = db.get(User, target_user_id)
    if target is None:
        raise NotFoundError("User not found.")
    if actor.role == "admin":
        return target
    if actor.role == "mentor":
        allowed_batch_ids = {a.batch_id for a in actor.mentor_batches}
        if target.batch_id not in allowed_batch_ids:
            raise ForbiddenError("You can only assess interns in your assigned batches.")
        return target
    raise ForbiddenError("Only mentors and admins can view or submit skill assessments for other users.")


def submit_assessment(
    db: Session,
    actor: User,
    *,
    user_id: int,
    skill_name: str,
    proficiency: int,
    phase: str,
) -> dict:
    _resolve_assessor(db, actor)
    target = _can_access_user(db, actor, user_id)

    existing = db.scalar(
        select(SkillAssessment).where(
            SkillAssessment.user_id == target.id,
            SkillAssessment.skill_name == skill_name,
            SkillAssessment.phase == phase,
        )
    )
    if existing is not None:
        raise ConflictError(
            f"Skill '{skill_name}' already assessed for phase '{phase}' on user {user_id}. "
            "Assessments are immutable once submitted."
        )

    assessment = SkillAssessment(
        user_id=target.id,
        skill_name=skill_name,
        proficiency=proficiency,
        phase=phase,
        assessed_by=actor.id,
        created_at=_now(),
    )
    db.add(assessment)
    db.flush()
    return skill_assessment_to_dict(assessment)


def submit_assessments_bulk(
    db: Session,
    actor: User,
    *,
    assessments: list[dict],
    phase: str,
) -> list[dict]:
    _resolve_assessor(db, actor)
    results: list[dict] = []
    for item in assessments:
        result = submit_assessment(
            db,
            actor,
            user_id=item["user_id"],
            skill_name=item["skill_name"],
            proficiency=item["proficiency"],
            phase=phase,
        )
        results.append(result)
    return results


def get_assessments(
    db: Session,
    actor: User,
    *,
    user_id: Optional[int] = None,
    phase: Optional[str] = None,
) -> list[dict]:
    query = select(SkillAssessment)

    if actor.role != "admin":
        if actor.role == "mentor":
            allowed_batch_ids = {a.batch_id for a in actor.mentor_batches}
            if user_id is not None:
                target = db.get(User, user_id)
                if target is None or target.batch_id not in allowed_batch_ids:
                    raise ForbiddenError("You can only view assessments for interns in your assigned batches.")
                query = query.where(SkillAssessment.user_id == user_id)
            else:
                interns_query = select(User.id).where(User.batch_id.in_(allowed_batch_ids))
                intern_ids = [row[0] for row in db.execute(interns_query).all()]
                query = query.where(SkillAssessment.user_id.in_(intern_ids))
        else:
            if user_id is not None and user_id != actor.id:
                raise ForbiddenError("You can only view your own assessments.")
            query = query.where(SkillAssessment.user_id == actor.id)
    elif user_id is not None:
        query = query.where(SkillAssessment.user_id == user_id)

    if phase is not None:
        query = query.where(SkillAssessment.phase == phase)

    query = query.order_by(SkillAssessment.skill_name, SkillAssessment.phase)
    rows = db.scalars(query).all()
    return [skill_assessment_to_dict(r) for r in rows]


def compute_skill_growth(
    db: Session,
    actor: User,
    *,
    user_id: int,
) -> SkillGrowthResponse:
    if actor.role != "admin":
        _can_access_user(db, actor, user_id)

    target = db.get(User, user_id)
    if target is None:
        raise NotFoundError("User not found.")

    rows = db.scalars(select(SkillAssessment).where(SkillAssessment.user_id == user_id)).all()

    baseline_map: dict[str, SkillAssessment] = {}
    final_map: dict[str, SkillAssessment] = {}
    for r in rows:
        if r.phase == "baseline":
            baseline_map[r.skill_name] = r
        elif r.phase == "final":
            final_map[r.skill_name] = r

    all_skills = set(baseline_map.keys()) | set(final_map.keys())
    deltas: list[SkillDelta] = []
    improved = 0
    unchanged = 0
    new_in_final = 0
    not_assessed_in_final = 0

    for skill in sorted(all_skills):
        b = baseline_map.get(skill)
        f = final_map.get(skill)
        b_val = b.proficiency if b else None
        f_val = f.proficiency if f else None
        delta_val = (f_val - b_val) if (b_val is not None and f_val is not None) else None

        if b is not None and f is not None:
            if delta_val is not None and delta_val > 0:
                improved += 1
            elif delta_val == 0:
                unchanged += 1
            else:
                unchanged += 1
        elif b is None and f is not None:
            new_in_final += 1
        elif b is not None and f is None:
            not_assessed_in_final += 1

        deltas.append(
            SkillDelta(
                skill_name=skill,
                baseline_proficiency=b_val,
                baseline_label=PROFICIENCY_LABELS.get(b_val, "") if b_val else "",
                final_proficiency=f_val,
                final_label=PROFICIENCY_LABELS.get(f_val, "") if f_val else "",
                delta=delta_val,
                delta_label=_delta_label(delta_val),
            )
        )

    return SkillGrowthResponse(
        user_id=target.id,
        user_name=target.name,
        deltas=deltas,
        summary={
            "improved": improved,
            "unchanged": unchanged,
            "new_in_final": new_in_final,
            "not_assessed_in_final": not_assessed_in_final,
        },
    )


def _delta_label(delta: int | None) -> str:
    if delta is None:
        return ""
    if delta > 0:
        return f"+{delta}"
    if delta < 0:
        return str(delta)
    return "0"
