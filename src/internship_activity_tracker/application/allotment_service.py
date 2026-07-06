from __future__ import annotations

from datetime import date, datetime

from sqlalchemy import delete, select
from sqlalchemy.orm import Session, selectinload

from internship_activity_tracker.application.access import can_access_batch, require_role
from internship_activity_tracker.application.exceptions import ConflictError, ForbiddenError, NotFoundError
from internship_activity_tracker.application.serializers import (
    allotment_preference_to_dict,
    allotment_result_to_dict,
    project_opening_to_dict,
)
from internship_activity_tracker.application.team_service import join_team
from internship_activity_tracker.infrastructure.models import (
    AllotmentPreference,
    AllotmentResult,
    Batch,
    ProjectOpening,
    SkillAssessment,
    Team,
    User,
)


def list_project_openings(session: Session, actor: User, batch_id: int) -> list[dict]:
    if actor.role != "admin" and not can_access_batch(session, actor, batch_id):
        raise ForbiddenError("You do not have access to this batch's project openings.")

    openings = session.scalars(
        select(ProjectOpening)
        .options(selectinload(ProjectOpening.batch), selectinload(ProjectOpening.creator))
        .where(ProjectOpening.batch_id == batch_id)
        .order_by(ProjectOpening.title)
    ).all()
    return [project_opening_to_dict(o) for o in openings]


def get_project_opening(session: Session, actor: User, opening_id: int) -> dict:
    opening = session.scalar(
        select(ProjectOpening)
        .options(selectinload(ProjectOpening.batch), selectinload(ProjectOpening.creator))
        .where(ProjectOpening.id == opening_id)
    )
    if not opening:
        raise NotFoundError("Project opening not found.")

    if actor.role != "admin" and not can_access_batch(session, actor, opening.batch_id):
        raise ForbiddenError("You do not have access to this project opening.")

    return project_opening_to_dict(opening)


def create_project_opening(session: Session, actor: User, batch_id: int, data: dict) -> dict:
    if actor.role not in ("admin", "mentor"):
        raise ForbiddenError("Only admins and mentors can create project openings.")

    if actor.role == "mentor" and not can_access_batch(session, actor, batch_id):
        raise ForbiddenError("You do not have access to this batch.")

    batch = session.get(Batch, batch_id)
    if not batch:
        raise NotFoundError("Batch not found.")

    title = data.get("title", "").strip()
    if not title:
        raise ConflictError("Title is required.")

    opening = ProjectOpening(
        batch_id=batch_id,
        title=title,
        description=data.get("description"),
        required_skills=data.get("required_skills"),
        capacity=data.get("capacity", 1),
        created_by=actor.id,
        created_at=datetime.utcnow(),
    )
    session.add(opening)
    session.flush()
    return project_opening_to_dict(opening)


def update_project_opening(session: Session, actor: User, opening_id: int, data: dict) -> dict:
    if actor.role not in ("admin", "mentor"):
        raise ForbiddenError("Only admins and mentors can update project openings.")

    opening = session.scalar(
        select(ProjectOpening)
        .options(selectinload(ProjectOpening.batch), selectinload(ProjectOpening.creator))
        .where(ProjectOpening.id == opening_id)
    )
    if not opening:
        raise NotFoundError("Project opening not found.")

    if actor.role == "mentor" and not can_access_batch(session, actor, opening.batch_id):
        raise ForbiddenError("You do not have access to this batch.")

    if "title" in data:
        title = data["title"].strip()
        if not title:
            raise ConflictError("Title cannot be empty.")
        opening.title = title

    if "description" in data:
        opening.description = data["description"]

    if "required_skills" in data:
        opening.required_skills = data["required_skills"]

    if "capacity" in data:
        opening.capacity = data["capacity"]

    session.flush()
    return project_opening_to_dict(opening)


def delete_project_opening(session: Session, actor: User, opening_id: int) -> None:
    if actor.role not in ("admin", "mentor"):
        raise ForbiddenError("Only admins and mentors can delete project openings.")

    opening = session.get(ProjectOpening, opening_id)
    if not opening:
        raise NotFoundError("Project opening not found.")

    if actor.role == "mentor" and not can_access_batch(session, actor, opening.batch_id):
        raise ForbiddenError("You do not have access to this batch.")

    session.delete(opening)
    session.flush()


def get_my_preferences(session: Session, actor: User) -> list[dict]:
    require_role(actor, "intern")
    prefs = session.scalars(
        select(AllotmentPreference)
        .options(selectinload(AllotmentPreference.opening), selectinload(AllotmentPreference.user))
        .where(AllotmentPreference.user_id == actor.id)
        .order_by(AllotmentPreference.rank)
    ).all()
    return [allotment_preference_to_dict(p) for p in prefs]


def submit_preferences(session: Session, actor: User, preference_opening_ids: list[int]) -> list[dict]:
    require_role(actor, "intern")
    if not actor.batch_id:
        raise ForbiddenError("You are not assigned to any batch.")

    # Check if allotment is finalized for actor's batch
    is_finalized = (
        session.scalar(
            select(AllotmentResult)
            .join(User, AllotmentResult.user_id == User.id)
            .where(User.batch_id == actor.batch_id)
            .limit(1)
        )
        is not None
    )
    if is_finalized:
        raise ConflictError("Allotment has already been finalized for your batch.")

    # Verify all openings belong to the intern's batch
    openings = session.scalars(select(ProjectOpening).where(ProjectOpening.id.in_(preference_opening_ids))).all()

    if len(openings) != len(set(preference_opening_ids)):
        raise NotFoundError("One or more project openings not found.")

    for op in openings:
        if op.batch_id != actor.batch_id:
            raise ForbiddenError("One or more project openings do not belong to your batch.")

    # Delete existing preferences
    session.execute(delete(AllotmentPreference).where(AllotmentPreference.user_id == actor.id))

    # Insert new preferences in the given order (rank starts at 1)
    new_prefs = []
    submitted_at = datetime.utcnow()
    for rank, op_id in enumerate(preference_opening_ids, start=1):
        pref = AllotmentPreference(
            user_id=actor.id,
            opening_id=op_id,
            rank=rank,
            submitted_at=submitted_at,
        )
        session.add(pref)
        new_prefs.append(pref)

    session.flush()
    # Refresh to load relationships for serialization
    for p in new_prefs:
        session.refresh(p)
    return [allotment_preference_to_dict(p) for p in new_prefs]


def calculate_stable_matching(session: Session, batch_id: int) -> list[dict]:
    # 1. Get all interns who submitted preferences in this batch
    users_with_prefs = session.scalars(
        select(User)
        .join(AllotmentPreference, User.id == AllotmentPreference.user_id)
        .where(User.batch_id == batch_id)
        .distinct()
    ).all()

    user_ids = [u.id for u in users_with_prefs]
    if not user_ids:
        return []

    # 2. Get all project openings in this batch
    openings = session.scalars(select(ProjectOpening).where(ProjectOpening.batch_id == batch_id)).all()
    opening_capacities = {op.id: op.capacity for op in openings}

    # 3. Load baseline skill assessments for these users
    assessments = session.scalars(
        select(SkillAssessment).where(SkillAssessment.user_id.in_(user_ids), SkillAssessment.phase == "baseline")
    ).all()

    user_skills_map = {}
    for user_id in user_ids:
        user_skills_map[user_id] = {}
    for a in assessments:
        user_skills_map[a.user_id][a.skill_name.lower()] = a.proficiency

    # Check if they have at least one baseline assessment
    has_baseline_map = {}
    for user_id in user_ids:
        has_baseline_map[user_id] = any(a.user_id == user_id for a in assessments)

    # 4. Compute skill-fit score for each (user, opening) pair
    val_map = {"beginner": 1.0, "intermediate": 2.0, "advanced": 3.0, "expert": 4.0}
    scores = {}  # (user_id, opening_id) -> score or None

    for u in users_with_prefs:
        for op in openings:
            if not has_baseline_map[u.id]:
                scores[(u.id, op.id)] = None
            else:
                req_skills = op.required_skills or []
                if not req_skills:
                    scores[(u.id, op.id)] = 0.0
                else:
                    total_score = 0.0
                    for skill in req_skills:
                        prof = user_skills_map[u.id].get(skill.lower())
                        if prof:
                            total_score += val_map.get(prof.lower(), 0.0)
                    scores[(u.id, op.id)] = total_score

    # 5. Load preferences for each user
    preferences_db = session.scalars(
        select(AllotmentPreference)
        .where(AllotmentPreference.user_id.in_(user_ids))
        .order_by(AllotmentPreference.user_id, AllotmentPreference.rank)
    ).all()

    user_preferences = {}
    for u_id in user_ids:
        user_preferences[u_id] = []
    for pref in preferences_db:
        user_preferences[pref.user_id].append(pref.opening_id)

    # 6. Rank applicants for each opening
    # Opening prefers higher skill fit score; tiebreaker is lower user_id (deterministic)
    # If skill_fit_score is None, treat it as 0.0 for comparison purposes, but preserve None in results
    rank_map = {}  # opening_id -> {user_id: rank_index}
    for op in openings:

        def sort_key(u_id, op_id=op.id):
            score = scores[(u_id, op_id)]
            cmp_score = score if score is not None else 0.0
            return (cmp_score, -u_id)  # higher score first, lower user_id first

        sorted_users = sorted(user_ids, key=sort_key, reverse=True)
        rank_map[op.id] = {u_id: rank_idx for rank_idx, u_id in enumerate(sorted_users)}

    # 7. Gale-Shapley (Deferred Acceptance) algorithm
    matches = {}  # opening_id -> list of user_id (sorted by opening preference rank index)
    proposals = dict.fromkeys(user_ids, 0)  # user_id -> index of next preferred opening to propose to

    active_applicants = list(user_ids)
    while active_applicants:
        u_id = active_applicants.pop(0)
        pref_list = user_preferences[u_id]
        idx = proposals[u_id]
        if idx >= len(pref_list):
            # Proposed to all preferred projects and got rejected by all
            continue
        op_id = pref_list[idx]
        proposals[u_id] += 1

        current_matches = matches.setdefault(op_id, [])
        capacity = opening_capacities[op_id]

        if len(current_matches) < capacity:
            current_matches.append(u_id)
            current_matches.sort(key=lambda x: rank_map[op_id][x])
        else:
            worst_matched = current_matches[-1]
            if rank_map[op_id][u_id] < rank_map[op_id][worst_matched]:
                current_matches[-1] = u_id
                current_matches.sort(key=lambda x: rank_map[op_id][x])
                active_applicants.append(worst_matched)
            else:
                active_applicants.append(u_id)

    # Format matches into result dictionaries
    results = []
    # Track which users got matched
    matched_user_ids = set()
    for op_id, u_ids in matches.items():
        for u_id in u_ids:
            matched_user_ids.add(u_id)
            pref_list = user_preferences[u_id]
            matched_rank = pref_list.index(op_id) + 1
            results.append(
                {
                    "user_id": u_id,
                    "opening_id": op_id,
                    "matched_preference_rank": matched_rank,
                    "skill_fit_score": scores[(u_id, op_id)],
                }
            )

    # Include unmatched users
    for u_id in user_ids:
        if u_id not in matched_user_ids:
            results.append(
                {
                    "user_id": u_id,
                    "opening_id": None,
                    "matched_preference_rank": None,
                    "skill_fit_score": None,
                }
            )

    return results


def run_allotment_matching(session: Session, actor: User, batch_id: int) -> list[dict]:
    if actor.role not in ("admin", "mentor"):
        raise ForbiddenError("Only admins and mentors can run allotment matching.")

    if actor.role == "mentor" and not can_access_batch(session, actor, batch_id):
        raise ForbiddenError("You do not have access to this batch.")

    batch = session.get(Batch, batch_id)
    if not batch:
        raise NotFoundError("Batch not found.")

    raw_results = calculate_stable_matching(session, batch_id)

    # Format for preview
    serialized_results = []
    for r in raw_results:
        user = session.get(User, r["user_id"])
        opening = session.get(ProjectOpening, r["opening_id"]) if r["opening_id"] else None
        serialized_results.append(
            {
                "user_id": r["user_id"],
                "user_name": user.name if user else "",
                "opening_id": r["opening_id"],
                "opening_title": opening.title if opening else "Unmatched",
                "matched_preference_rank": r["matched_preference_rank"],
                "skill_fit_score": float(r["skill_fit_score"]) if r["skill_fit_score"] is not None else None,
            }
        )
    return serialized_results


def finalize_allotment(session: Session, actor: User, batch_id: int) -> list[dict]:
    if actor.role not in ("admin", "mentor"):
        raise ForbiddenError("Only admins and mentors can finalize allotment.")

    if actor.role == "mentor" and not can_access_batch(session, actor, batch_id):
        raise ForbiddenError("You do not have access to this batch.")

    batch = session.get(Batch, batch_id)
    if not batch:
        raise NotFoundError("Batch not found.")

    # Check if allotment is already finalized
    existing_result = session.scalar(
        select(AllotmentResult).join(User, AllotmentResult.user_id == User.id).where(User.batch_id == batch_id).limit(1)
    )
    if existing_result:
        raise ConflictError("Allotment has already been finalized for this batch.")

    # Calculate matching
    raw_results = calculate_stable_matching(session, batch_id)

    finalized_at = datetime.utcnow()
    db_results = []

    # Apply matches
    for r in raw_results:
        result = AllotmentResult(
            user_id=r["user_id"],
            opening_id=r["opening_id"],
            matched_preference_rank=r["matched_preference_rank"],
            skill_fit_score=r["skill_fit_score"],
            finalized_by=actor.id,
            finalized_at=finalized_at,
        )
        session.add(result)
        db_results.append(result)

        # Apply team membership if matched
        if r["opening_id"] is not None:
            opening = session.get(ProjectOpening, r["opening_id"])
            user = session.get(User, r["user_id"])
            if opening and user:
                # Find or create a team for the project opening in this batch
                # Since team names must be globally unique, let's look for a team with that name first
                team = session.scalar(select(Team).where(Team.name == opening.title, Team.batch_id == batch_id))
                if not team:
                    # Let's check if the name is globally unique
                    existing_global_team = session.scalar(select(Team).where(Team.name == opening.title))
                    team_name = opening.title
                    if existing_global_team:
                        # Append batch name or batch id to make it globally unique
                        team_name = f"{opening.title} ({batch.name})"

                    team = Team(
                        name=team_name,
                        batch_id=batch_id,
                        start_date=date.today().isoformat(),
                        end_date=None,
                        created_by=actor.id,
                    )
                    session.add(team)
                    session.flush()

                # Apply team assignment using team_service's join_team function
                join_team(session, actor=actor, team_id=team.id, target_user=user)

    session.flush()
    # Refresh to load relationships
    for dbr in db_results:
        session.refresh(dbr)

    return [allotment_result_to_dict(dbr) for dbr in db_results]
