from __future__ import annotations

from sqlalchemy import select
from sqlalchemy.orm import Session

from internship_activity_tracker.application.access import can_access_batch
from internship_activity_tracker.application.exceptions import ForbiddenError, NotFoundError
from internship_activity_tracker.infrastructure.models import (
    Certification,
    Education,
    Experience,
    ProfileProject,
    Skill,
    User,
    Volunteering,
)

# ── Helpers ───────────────────────────────────────────────────────────────────


def _ensure_owns_entry(session: Session, user: User, model, entry_id: int):
    entry = session.get(model, entry_id)
    if entry is None:
        raise NotFoundError(f"{model.__name__} entry not found.")
    if entry.user_id != user.id:
        raise ForbiddenError("You can only edit your own entries.")
    return entry


# ── Education ─────────────────────────────────────────────────────────────────


def list_education(session: Session, user: User, target_user_id: int | None = None) -> list[dict]:
    uid = target_user_id if target_user_id is not None else user.id
    rows = session.scalars(
        select(Education).where(Education.user_id == uid).order_by(Education.start_date.desc().nullslast())
    ).all()
    return [_education_to_dict(r) for r in rows]


def create_education(session: Session, user: User, payload: dict) -> dict:
    entry = Education(user_id=user.id, **payload)
    session.add(entry)
    session.flush()
    return _education_to_dict(entry)


def update_education(session: Session, user: User, entry_id: int, payload: dict) -> dict:
    entry = _ensure_owns_entry(session, user, Education, entry_id)
    for key, value in payload.items():
        setattr(entry, key, value)
    session.flush()
    return _education_to_dict(entry)


def delete_education(session: Session, user: User, entry_id: int) -> None:
    entry = _ensure_owns_entry(session, user, Education, entry_id)
    session.delete(entry)


# ── Experience ────────────────────────────────────────────────────────────────


def list_experience(session: Session, user: User, target_user_id: int | None = None) -> list[dict]:
    uid = target_user_id if target_user_id is not None else user.id
    rows = session.scalars(
        select(Experience).where(Experience.user_id == uid).order_by(Experience.start_date.desc().nullslast())
    ).all()
    return [_experience_to_dict(r) for r in rows]


def create_experience(session: Session, user: User, payload: dict) -> dict:
    entry = Experience(user_id=user.id, **payload)
    session.add(entry)
    session.flush()
    return _experience_to_dict(entry)


def update_experience(session: Session, user: User, entry_id: int, payload: dict) -> dict:
    entry = _ensure_owns_entry(session, user, Experience, entry_id)
    for key, value in payload.items():
        setattr(entry, key, value)
    session.flush()
    return _experience_to_dict(entry)


def delete_experience(session: Session, user: User, entry_id: int) -> None:
    entry = _ensure_owns_entry(session, user, Experience, entry_id)
    session.delete(entry)


# ── Certification ─────────────────────────────────────────────────────────────


def list_certifications(session: Session, user: User, target_user_id: int | None = None) -> list[dict]:
    uid = target_user_id if target_user_id is not None else user.id
    rows = session.scalars(
        select(Certification).where(Certification.user_id == uid).order_by(Certification.issue_date.desc().nullslast())
    ).all()
    return [_certification_to_dict(r) for r in rows]


def create_certification(session: Session, user: User, payload: dict) -> dict:
    entry = Certification(user_id=user.id, **payload)
    session.add(entry)
    session.flush()
    return _certification_to_dict(entry)


def update_certification(session: Session, user: User, entry_id: int, payload: dict) -> dict:
    entry = _ensure_owns_entry(session, user, Certification, entry_id)
    for key, value in payload.items():
        setattr(entry, key, value)
    session.flush()
    return _certification_to_dict(entry)


def delete_certification(session: Session, user: User, entry_id: int) -> None:
    entry = _ensure_owns_entry(session, user, Certification, entry_id)
    session.delete(entry)


# ── ProfileProject ────────────────────────────────────────────────────────────


def list_projects(session: Session, user: User, target_user_id: int | None = None) -> list[dict]:
    uid = target_user_id if target_user_id is not None else user.id
    rows = session.scalars(
        select(ProfileProject)
        .where(ProfileProject.user_id == uid)
        .order_by(ProfileProject.start_date.desc().nullslast())
    ).all()
    return [_project_to_dict(r) for r in rows]


def create_project(session: Session, user: User, payload: dict) -> dict:
    entry = ProfileProject(user_id=user.id, **payload)
    session.add(entry)
    session.flush()
    return _project_to_dict(entry)


def update_project(session: Session, user: User, entry_id: int, payload: dict) -> dict:
    entry = _ensure_owns_entry(session, user, ProfileProject, entry_id)
    for key, value in payload.items():
        setattr(entry, key, value)
    session.flush()
    return _project_to_dict(entry)


def delete_project(session: Session, user: User, entry_id: int) -> None:
    entry = _ensure_owns_entry(session, user, ProfileProject, entry_id)
    session.delete(entry)


# ── Volunteering ──────────────────────────────────────────────────────────────


def list_volunteering(session: Session, user: User, target_user_id: int | None = None) -> list[dict]:
    uid = target_user_id if target_user_id is not None else user.id
    rows = session.scalars(
        select(Volunteering).where(Volunteering.user_id == uid).order_by(Volunteering.start_date.desc().nullslast())
    ).all()
    return [_volunteering_to_dict(r) for r in rows]


def create_volunteering(session: Session, user: User, payload: dict) -> dict:
    entry = Volunteering(user_id=user.id, **payload)
    session.add(entry)
    session.flush()
    return _volunteering_to_dict(entry)


def update_volunteering(session: Session, user: User, entry_id: int, payload: dict) -> dict:
    entry = _ensure_owns_entry(session, user, Volunteering, entry_id)
    for key, value in payload.items():
        setattr(entry, key, value)
    session.flush()
    return _volunteering_to_dict(entry)


def delete_volunteering(session: Session, user: User, entry_id: int) -> None:
    entry = _ensure_owns_entry(session, user, Volunteering, entry_id)
    session.delete(entry)


# ── Skill ─────────────────────────────────────────────────────────────────────


def list_skills(session: Session, user: User, target_user_id: int | None = None) -> list[dict]:
    uid = target_user_id if target_user_id is not None else user.id
    rows = session.scalars(select(Skill).where(Skill.user_id == uid).order_by(Skill.name)).all()
    return [_skill_to_dict(r) for r in rows]


def create_skill(session: Session, user: User, payload: dict) -> dict:
    name = payload.get("name", "").strip().lower()
    existing = session.scalar(select(Skill).where(Skill.user_id == user.id, Skill.name == name))
    if existing is not None:
        from internship_activity_tracker.application.exceptions import ConflictError

        raise ConflictError(f"Skill '{name}' already exists.")
    entry = Skill(user_id=user.id, name=name, proficiency=payload.get("proficiency"))
    session.add(entry)
    session.flush()
    return _skill_to_dict(entry)


def update_skill(session: Session, user: User, entry_id: int, payload: dict) -> dict:
    entry = _ensure_owns_entry(session, user, Skill, entry_id)
    if "name" in payload:
        name = payload["name"].strip().lower()
        duplicate = session.scalar(
            select(Skill).where(Skill.user_id == user.id, Skill.name == name, Skill.id != entry_id)
        )
        if duplicate is not None:
            from internship_activity_tracker.application.exceptions import ConflictError

            raise ConflictError(f"Skill '{name}' already exists.")
        entry.name = name
    if "proficiency" in payload:
        entry.proficiency = payload["proficiency"]
    session.flush()
    return _skill_to_dict(entry)


def delete_skill(session: Session, user: User, entry_id: int) -> None:
    entry = _ensure_owns_entry(session, user, Skill, entry_id)
    session.delete(entry)


# ── Full Profile ──────────────────────────────────────────────────────────────


def get_full_profile(session: Session, user: User, target_user_id: int | None = None) -> dict:
    uid = target_user_id if target_user_id is not None else user.id
    if uid != user.id:
        if user.role not in ("admin", "mentor"):
            raise ForbiddenError("You can only view your own profile.")
        if user.role == "mentor":
            target = session.get(User, uid)
            if target is None:
                raise NotFoundError("User not found.")
            if target.batch_id is None or not can_access_batch(session, user, target.batch_id):
                raise ForbiddenError("You can only view interns in your assigned batches.")
    return {
        "education": list_education(session, user, uid),
        "experience": list_experience(session, user, uid),
        "certifications": list_certifications(session, user, uid),
        "projects": list_projects(session, user, uid),
        "volunteering": list_volunteering(session, user, uid),
        "skills": list_skills(session, user, uid),
    }


# ── Serializers ───────────────────────────────────────────────────────────────


def _education_to_dict(entry: Education) -> dict:
    return {
        "id": entry.id,
        "user_id": entry.user_id,
        "institution_name": entry.institution_name,
        "degree": entry.degree,
        "field_of_study": entry.field_of_study,
        "start_date": entry.start_date,
        "end_date": entry.end_date,
        "grade": entry.grade,
        "description": entry.description,
    }


def _experience_to_dict(entry: Experience) -> dict:
    return {
        "id": entry.id,
        "user_id": entry.user_id,
        "title": entry.title,
        "organization": entry.organization,
        "employment_type": entry.employment_type,
        "location": entry.location,
        "start_date": entry.start_date,
        "end_date": entry.end_date,
        "description": entry.description,
    }


def _certification_to_dict(entry: Certification) -> dict:
    return {
        "id": entry.id,
        "user_id": entry.user_id,
        "name": entry.name,
        "issuing_organization": entry.issuing_organization,
        "issue_date": entry.issue_date,
        "expiration_date": entry.expiration_date,
        "credential_id": entry.credential_id,
        "credential_url": entry.credential_url,
    }


def _project_to_dict(entry: ProfileProject) -> dict:
    return {
        "id": entry.id,
        "user_id": entry.user_id,
        "title": entry.title,
        "description": entry.description,
        "tech_stack": entry.tech_stack,
        "project_url": entry.project_url,
        "repo_url": entry.repo_url,
        "gitlab_project_path": entry.gitlab_project_path,
        "start_date": entry.start_date,
        "end_date": entry.end_date,
    }


def _volunteering_to_dict(entry: Volunteering) -> dict:
    return {
        "id": entry.id,
        "user_id": entry.user_id,
        "organization": entry.organization,
        "role": entry.role,
        "cause": entry.cause,
        "start_date": entry.start_date,
        "end_date": entry.end_date,
        "description": entry.description,
    }


def _skill_to_dict(entry: Skill) -> dict:
    return {
        "id": entry.id,
        "user_id": entry.user_id,
        "name": entry.name,
        "proficiency": entry.proficiency,
    }
