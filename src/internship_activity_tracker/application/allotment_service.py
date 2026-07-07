from __future__ import annotations

from collections import defaultdict, deque
from dataclasses import dataclass
from datetime import datetime
from decimal import Decimal
from typing import Any

from sqlalchemy import bindparam, inspect, select, text
from sqlalchemy.orm import Session, selectinload

from internship_activity_tracker.application import team_service
from internship_activity_tracker.application.access import can_access_batch, require_admin, require_role
from internship_activity_tracker.application.exceptions import ConflictError, ForbiddenError, NotFoundError
from internship_activity_tracker.infrastructure.models import (
    AllotmentPreference,
    AllotmentResult,
    Batch,
    ProjectOpening,
    Team,
    User,
)


@dataclass(frozen=True)
class MatchProposal:
    user_id: int
    opening_id: int
    preference_rank: int
    skill_fit_score: float


def _now() -> datetime:
    return datetime.utcnow()


def _clean_skills(skills: list[str] | None) -> list[str]:
    if not skills:
        return []
    seen: set[str] = set()
    cleaned: list[str] = []
    for skill in skills:
        value = str(skill).strip()
        key = value.lower()
        if value and key not in seen:
            seen.add(key)
            cleaned.append(value)
    return cleaned


def _require_opening_manager(session: Session, actor: User, batch_id: int) -> None:
    if actor.role == "admin":
        return
    if actor.role == "mentor" and can_access_batch(session, actor, batch_id):
        return
    raise ForbiddenError("You do not have permission to manage project openings for this batch.")


def _get_opening(session: Session, opening_id: int) -> ProjectOpening:
    opening = session.scalar(
        select(ProjectOpening)
        .options(selectinload(ProjectOpening.batch), selectinload(ProjectOpening.preferences))
        .where(ProjectOpening.id == opening_id)
    )
    if opening is None:
        raise NotFoundError("Project opening not found.")
    return opening


def _batch_has_finalized_results(session: Session, batch_id: int) -> bool:
    return (
        session.scalar(
            select(AllotmentResult.id)
            .join(ProjectOpening, ProjectOpening.id == AllotmentResult.opening_id)
            .where(ProjectOpening.batch_id == batch_id)
            .limit(1)
        )
        is not None
    )


def _opening_to_dict(opening: ProjectOpening) -> dict:
    return {
        "id": opening.id,
        "batch_id": opening.batch_id,
        "batch_name": opening.batch.name if opening.batch else "",
        "title": opening.title,
        "description": opening.description or "",
        "required_skills": list(opening.required_skills or []),
        "capacity": opening.capacity,
        "created_by": opening.created_by,
        "created_at": opening.created_at.isoformat() if opening.created_at else "",
    }


def _preference_to_dict(preference: AllotmentPreference) -> dict:
    return {
        "id": preference.id,
        "user_id": preference.user_id,
        "opening_id": preference.opening_id,
        "opening_title": preference.opening.title if preference.opening else "",
        "rank": preference.rank,
        "submitted_at": preference.submitted_at.isoformat() if preference.submitted_at else "",
    }


def _result_to_dict(result: AllotmentResult) -> dict:
    return {
        "id": result.id,
        "user_id": result.user_id,
        "user_name": result.user.name if result.user else "",
        "user_corpus_username": result.user.corpus_username if result.user else "",
        "opening_id": result.opening_id,
        "opening_title": result.opening.title if result.opening else "",
        "matched_preference_rank": result.matched_preference_rank,
        "skill_fit_score": float(result.skill_fit_score) if result.skill_fit_score is not None else None,
        "finalized_by": result.finalized_by,
        "finalized_at": result.finalized_at.isoformat() if result.finalized_at else "",
    }


def create_opening(
    session: Session,
    actor: User,
    *,
    batch_id: int,
    title: str,
    description: str | None = None,
    required_skills: list[str] | None = None,
    capacity: int,
) -> dict:
    _require_opening_manager(session, actor, batch_id)
    if session.get(Batch, batch_id) is None:
        raise NotFoundError("Batch not found.")
    title = title.strip()
    if not title:
        raise ConflictError("Project opening title is required.")
    if capacity < 1:
        raise ConflictError("Project opening capacity must be at least 1.")
    opening = ProjectOpening(
        batch_id=batch_id,
        title=title,
        description=(description or "").strip() or None,
        required_skills=_clean_skills(required_skills),
        capacity=capacity,
        created_by=actor.id,
        created_at=_now(),
    )
    session.add(opening)
    session.flush()
    return _opening_to_dict(opening)


def list_openings(session: Session, actor: User, *, batch_id: int | None = None) -> list[dict]:
    query = select(ProjectOpening).options(selectinload(ProjectOpening.batch)).order_by(ProjectOpening.title)
    if batch_id is not None:
        query = query.where(ProjectOpening.batch_id == batch_id)
    openings = session.scalars(query).all()
    if actor.role == "intern":
        openings = [opening for opening in openings if actor.batch_id == opening.batch_id]
    elif actor.role == "mentor":
        openings = [opening for opening in openings if can_access_batch(session, actor, opening.batch_id)]
    elif actor.role != "admin":
        openings = []
    return [_opening_to_dict(opening) for opening in openings]


def update_opening(
    session: Session,
    actor: User,
    opening_id: int,
    *,
    title: str | None = None,
    description: str | None = None,
    required_skills: list[str] | None = None,
    capacity: int | None = None,
) -> dict:
    opening = _get_opening(session, opening_id)
    _require_opening_manager(session, actor, opening.batch_id)
    if _batch_has_finalized_results(session, opening.batch_id):
        raise ConflictError("Allotment has already been finalized for this batch.")
    if title is not None and title.strip():
        opening.title = title.strip()
    if description is not None:
        opening.description = description.strip() or None
    if required_skills is not None:
        opening.required_skills = _clean_skills(required_skills)
    if capacity is not None:
        if capacity < 1:
            raise ConflictError("Project opening capacity must be at least 1.")
        opening.capacity = capacity
    session.flush()
    return _opening_to_dict(opening)


def delete_opening(session: Session, actor: User, opening_id: int) -> None:
    opening = _get_opening(session, opening_id)
    _require_opening_manager(session, actor, opening.batch_id)
    if _batch_has_finalized_results(session, opening.batch_id):
        raise ConflictError("Allotment has already been finalized for this batch.")
    session.delete(opening)


def submit_preferences(session: Session, actor: User, *, opening_ids: list[int]) -> list[dict]:
    require_role(actor, "intern")
    if actor.batch_id is None:
        raise ConflictError("You must be assigned to a batch before submitting allotment preferences.")
    if _batch_has_finalized_results(session, actor.batch_id):
        raise ConflictError("Allotment has already been finalized for this batch.")
    if not opening_ids:
        raise ConflictError("Submit at least one project opening preference.")
    if len(opening_ids) != len(set(opening_ids)):
        raise ConflictError("Preference list cannot contain duplicate project openings.")

    openings = session.scalars(select(ProjectOpening).where(ProjectOpening.id.in_(opening_ids))).all()
    opening_by_id = {opening.id: opening for opening in openings}
    missing = [opening_id for opening_id in opening_ids if opening_id not in opening_by_id]
    if missing:
        raise NotFoundError("One or more project openings were not found.")
    if any(opening.batch_id != actor.batch_id for opening in openings):
        raise ForbiddenError("You can only rank project openings from your own batch.")

    existing = session.scalars(select(AllotmentPreference).where(AllotmentPreference.user_id == actor.id)).all()
    for row in existing:
        session.delete(row)
    session.flush()

    submitted_at = _now()
    preferences = [
        AllotmentPreference(user_id=actor.id, opening_id=opening_id, rank=index + 1, submitted_at=submitted_at)
        for index, opening_id in enumerate(opening_ids)
    ]
    session.add_all(preferences)
    session.flush()
    return [_preference_to_dict(pref) for pref in preferences]


def list_my_preferences(session: Session, actor: User) -> list[dict]:
    rows = session.scalars(
        select(AllotmentPreference)
        .options(selectinload(AllotmentPreference.opening))
        .where(AllotmentPreference.user_id == actor.id)
        .order_by(AllotmentPreference.rank)
    ).all()
    return [_preference_to_dict(row) for row in rows]


def _flatten_skill_value(value: Any) -> float | None:
    if isinstance(value, dict):
        for key in ("proficiency", "rating", "score", "level"):
            if key in value:
                return _flatten_skill_value(value[key])
        return None
    try:
        return float(value)
    except (TypeError, ValueError):
        return None


def _load_skill_scores(session: Session, user_ids: set[int]) -> dict[int, dict[str, float]]:
    if not user_ids or session.bind is None:
        return {}
    inspector = inspect(session.connection())
    tables = set(inspector.get_table_names())
    candidates = ["skill_assessments", "baseline_skill_assessments", "skill_proficiencies"]
    scores: dict[int, dict[str, float]] = defaultdict(dict)

    for table_name in candidates:
        if table_name not in tables:
            continue
        columns = {col["name"] for col in inspector.get_columns(table_name)}
        quoted = f'"{table_name}"'
        if {"user_id", "skill_name", "proficiency"}.issubset(columns):
            phase_clause = " AND phase = 'baseline'" if "phase" in columns else ""
            stmt = text(
                f"SELECT user_id, skill_name, proficiency FROM {quoted} WHERE user_id IN :user_ids{phase_clause}"
            ).bindparams(bindparam("user_ids", expanding=True))
            rows = session.execute(stmt, {"user_ids": list(user_ids)}).all()
            for user_id, skill_name, proficiency in rows:
                value = _flatten_skill_value(proficiency)
                if skill_name and value is not None:
                    scores[int(user_id)][str(skill_name).strip().lower()] = value
            if scores:
                return scores
        json_col = next((name for name in ("skills", "ratings", "proficiencies", "assessment") if name in columns), None)
        if "user_id" in columns and json_col:
            phase_clause = " AND phase = 'baseline'" if "phase" in columns else ""
            stmt = text(f"SELECT user_id, {json_col} FROM {quoted} WHERE user_id IN :user_ids{phase_clause}").bindparams(
                bindparam("user_ids", expanding=True)
            )
            rows = session.execute(stmt, {"user_ids": list(user_ids)}).all()
            for user_id, payload in rows:
                if not isinstance(payload, dict):
                    continue
                for skill_name, raw_value in payload.items():
                    value = _flatten_skill_value(raw_value)
                    if skill_name and value is not None:
                        scores[int(user_id)][str(skill_name).strip().lower()] = value
            if scores:
                return scores
    return scores


def _skill_fit(opening: ProjectOpening, skill_scores: dict[str, float]) -> float:
    required = [skill.strip().lower() for skill in (opening.required_skills or []) if str(skill).strip()]
    if not required:
        return 0.0
    values = [skill_scores.get(skill, 0.0) for skill in required]
    return round(sum(values) / len(required), 2)


def compute_allotment(session: Session, actor: User, *, batch_id: int) -> list[dict]:
    _require_opening_manager(session, actor, batch_id)
    openings = session.scalars(select(ProjectOpening).where(ProjectOpening.batch_id == batch_id)).all()
    if not openings:
        raise ConflictError("No project openings are defined for this batch.")
    opening_by_id = {opening.id: opening for opening in openings}
    preferences = session.scalars(
        select(AllotmentPreference)
        .join(ProjectOpening, ProjectOpening.id == AllotmentPreference.opening_id)
        .where(ProjectOpening.batch_id == batch_id)
        .order_by(AllotmentPreference.user_id, AllotmentPreference.rank)
    ).all()
    if not preferences:
        return []

    user_ids = {pref.user_id for pref in preferences}
    needs_skill_scores = any(opening.required_skills for opening in openings)
    skill_scores = _load_skill_scores(session, user_ids) if needs_skill_scores else {}
    user_preferences: dict[int, list[AllotmentPreference]] = defaultdict(list)
    for pref in preferences:
        user_preferences[pref.user_id].append(pref)

    held: dict[int, list[MatchProposal]] = defaultdict(list)
    rejected = deque(user_preferences)
    next_choice: dict[int, int] = defaultdict(int)

    while rejected:
        user_id = rejected.popleft()
        choices = user_preferences[user_id]
        index = next_choice[user_id]
        if index >= len(choices):
            continue
        pref = choices[index]
        next_choice[user_id] += 1
        opening = opening_by_id[pref.opening_id]
        proposal = MatchProposal(
            user_id=user_id,
            opening_id=opening.id,
            preference_rank=pref.rank,
            skill_fit_score=_skill_fit(opening, skill_scores.get(user_id, {})),
        )
        candidates = held[opening.id] + [proposal]
        candidates.sort(key=lambda item: (-item.skill_fit_score, item.preference_rank, item.user_id))
        held[opening.id] = candidates[: opening.capacity]
        for dropped in candidates[opening.capacity :]:
            rejected.append(dropped.user_id)

    matched_by_user = {proposal.user_id: proposal for proposals in held.values() for proposal in proposals}
    results = []
    for user_id in sorted(user_preferences):
        proposal = matched_by_user.get(user_id)
        results.append(
            {
                "user_id": user_id,
                "opening_id": proposal.opening_id if proposal else None,
                "matched_preference_rank": proposal.preference_rank if proposal else None,
                "skill_fit_score": proposal.skill_fit_score if proposal else None,
            }
        )
    return results


def _team_name_for_opening(session: Session, opening: ProjectOpening) -> str:
    existing = session.scalar(select(Team).where(Team.batch_id == opening.batch_id, Team.name == opening.title))
    if existing is not None:
        return existing.name
    if session.scalar(select(Team.id).where(Team.name == opening.title)) is None:
        return opening.title
    base = f"{opening.title} (Opening {opening.id})"
    candidate = base
    suffix = 2
    while session.scalar(select(Team.id).where(Team.name == candidate)) is not None:
        candidate = f"{base} {suffix}"
        suffix += 1
    return candidate


def _team_for_opening(session: Session, actor: User, opening: ProjectOpening) -> Team:
    team = session.scalar(select(Team).where(Team.batch_id == opening.batch_id, Team.name == opening.title))
    if team is not None:
        return team
    team_record = team_service.create_team(
        session,
        actor,
        name=_team_name_for_opening(session, opening),
        batch_id=opening.batch_id,
    )
    team = session.get(Team, team_record["id"])
    if team is None:
        raise NotFoundError("Allotment team could not be created.")
    return team


def finalize_allotment(session: Session, actor: User, *, batch_id: int) -> list[dict]:
    require_admin(actor)
    if _batch_has_finalized_results(session, batch_id):
        raise ConflictError("Allotment has already been finalized for this batch.")
    matches = compute_allotment(session, actor, batch_id=batch_id)
    opening_ids = {match["opening_id"] for match in matches if match["opening_id"] is not None}
    openings = {
        opening.id: opening for opening in session.scalars(select(ProjectOpening).where(ProjectOpening.id.in_(opening_ids)))
    }

    now = _now()
    rows: list[AllotmentResult] = []
    for match in matches:
        opening_id = match["opening_id"]
        row = AllotmentResult(
            user_id=match["user_id"],
            opening_id=opening_id,
            matched_preference_rank=match["matched_preference_rank"],
            skill_fit_score=Decimal(str(match["skill_fit_score"])) if match["skill_fit_score"] is not None else None,
            finalized_by=actor.id,
            finalized_at=now,
        )
        session.add(row)
        rows.append(row)
        if opening_id is None:
            continue
        user = session.get(User, match["user_id"])
        opening = openings[opening_id]
        if user is not None:
            team = _team_for_opening(session, actor, opening)
            team_service.join_team(session, actor, team.id, target_user=user)
    session.flush()
    return [_result_to_dict(row) for row in rows]


def list_results(session: Session, actor: User, *, batch_id: int | None = None) -> list[dict]:
    query = (
        select(AllotmentResult)
        .options(
            selectinload(AllotmentResult.user),
            selectinload(AllotmentResult.opening),
        )
        .order_by(AllotmentResult.finalized_at.desc(), AllotmentResult.id)
    )
    if actor.role == "intern":
        query = query.where(AllotmentResult.user_id == actor.id)
    elif batch_id is not None:
        query = query.join(ProjectOpening, ProjectOpening.id == AllotmentResult.opening_id).where(
            ProjectOpening.batch_id == batch_id
        )
    rows = session.scalars(query).all()
    if actor.role == "mentor":
        rows = [row for row in rows if row.opening and can_access_batch(session, actor, row.opening.batch_id)]
    elif actor.role not in {"admin", "intern"}:
        rows = []
    return [_result_to_dict(row) for row in rows]
