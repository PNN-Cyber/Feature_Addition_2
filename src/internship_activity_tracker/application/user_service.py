from __future__ import annotations

from typing import Any

from sqlalchemy import or_, select
from sqlalchemy.orm import Session, selectinload

from internship_activity_tracker.application.access import require_admin
from internship_activity_tracker.application.exceptions import ConflictError, ForbiddenError, NotFoundError
from internship_activity_tracker.application.serializers import membership_to_dict, user_to_dict
from internship_activity_tracker.infrastructure.models import Batch, TeamMembership, User


def _get_user(session: Session, user_id: int) -> User:
    user = session.scalar(
        select(User)
        .options(selectinload(User.batch), selectinload(User.team), selectinload(User.memberships))
        .where(User.id == user_id)
    )
    if user is None:
        raise NotFoundError("User not found.")
    return user


def get_user_by_corpus_username(session: Session, corpus_username: str) -> User | None:
    return session.scalar(
        select(User)
        .options(selectinload(User.batch), selectinload(User.team), selectinload(User.mentor_batches))
        .where(User.corpus_username == corpus_username)
    )


def list_users(
    session: Session,
    actor: User,
    *,
    q: str | None = None,
    team_ids: list[int] | None = None,
    batch_ids: list[int] | None = None,
) -> list[dict]:
    query = select(User).options(selectinload(User.batch), selectinload(User.team)).order_by(User.name)
    if q and q.strip():
        pattern = f"%{q.strip()}%"
        query = query.where(
            or_(
                User.name.ilike(pattern),
                User.corpus_username.ilike(pattern),
                User.gitlab_username.ilike(pattern),
            )
        )
    if team_ids:
        query = query.where(User.team_id.in_(team_ids))
    if batch_ids:
        query = query.where(User.batch_id.in_(batch_ids))
    users = session.scalars(query).all()
    if actor.role == "mentor":
        allowed = {assignment.batch_id for assignment in actor.mentor_batches}
        users = [user for user in users if user.batch_id in allowed]
    return [user_to_dict(user) for user in users]


def search_users(session: Session, actor: User, query: str) -> list[dict]:
    return list_users(session, actor, q=query)


def get_user(session: Session, actor: User, user_id: int) -> dict:
    user = _get_user(session, user_id)
    if actor.role == "mentor":
        allowed = {assignment.batch_id for assignment in actor.mentor_batches}
        if user.batch_id not in allowed:
            from internship_activity_tracker.application.exceptions import ForbiddenError

            raise ForbiddenError("You do not have access to this user.")
    return user_to_dict(user)


def update_self_profile(session: Session, actor: User, payload: dict) -> dict:
    actor.gitlab_username = (payload.get("gitlab_username") or actor.gitlab_username or "").strip() or None
    actor.global_username = (payload.get("global_username") or actor.global_username or "").strip() or None
    actor.global_email = (payload.get("global_email") or actor.global_email or "").strip() or None
    actor.date_of_joining = (payload.get("date_of_joining") or actor.date_of_joining or "").strip() or None
    if actor.gitlab_username:
        existing = session.scalar(
            select(User).where(User.gitlab_username == actor.gitlab_username, User.id != actor.id)
        )
        if existing is not None:
            raise ConflictError("That GitLab username is already linked to another user.")
    session.flush()
    return user_to_dict(actor)


def update_user_profile(session: Session, actor: User, user_id: int, payload: dict) -> dict:
    require_admin(actor)
    user = _get_user(session, user_id)
    if "name" in payload:
        name = str(payload.get("name") or "").strip()
        if not name:
            raise ConflictError("Name cannot be empty.")
        user.name = name
    for field in (
        "email",
        "institution_id",
        "institution_name",
        "gitlab_username",
        "global_username",
        "global_email",
        "date_of_joining",
    ):
        if field in payload:
            setattr(user, field, str(payload.get(field) or "").strip() or None)
    if "batch_id" in payload:
        new_batch_id = payload.get("batch_id")
        if new_batch_id != user.batch_id and user.batch_id is not None:
            from internship_activity_tracker.application.mentor_group_service import (
                remove_intern_from_all_groups_in_batch,
            )

            remove_intern_from_all_groups_in_batch(session, user.id, user.batch_id)
        user.batch_id = new_batch_id
    if "role" in payload:
        role = str(payload.get("role") or "").strip()
        if role not in {"intern", "mentor", "admin"}:
            raise ConflictError("Invalid role.")
        user.role = role
    if user.gitlab_username:
        existing = session.scalar(select(User).where(User.gitlab_username == user.gitlab_username, User.id != user.id))
        if existing is not None:
            raise ConflictError("That GitLab username is already linked to another user.")
    session.flush()
    return user_to_dict(user)


def set_self_batch(session: Session, actor: User, batch_id: int) -> dict:
    batch = session.get(Batch, batch_id)
    if batch is None:
        raise NotFoundError("Batch not found.")
    actor.batch_id = batch_id
    session.flush()
    return user_to_dict(actor)


def get_user_membership_history(session: Session, actor: User, user_id: int) -> list[dict]:
    if actor.role not in ("admin", "mentor"):
        raise ForbiddenError("Only admins and mentors can view member history.")
    user = _get_user(session, user_id)
    if actor.role == "mentor":
        allowed = {assignment.batch_id for assignment in actor.mentor_batches}
        if user.batch_id not in allowed:
            raise ForbiddenError("You do not have access to this user.")
    memberships = session.scalars(
        select(TeamMembership)
        .options(selectinload(TeamMembership.team), selectinload(TeamMembership.user))
        .where(TeamMembership.user_id == user_id)
        .order_by(TeamMembership.joined_at.desc())
    ).all()
    return [membership_to_dict(m) for m in memberships]


def delete_user(session: Session, actor: User, user_id: int) -> None:
    require_admin(actor)
    user = _get_user(session, user_id)
    session.delete(user)


def create_user(session: Session, actor: User, payload: dict) -> dict:
    require_admin(actor)
    username = str(payload["corpus_username"]).strip()
    existing = get_user_by_corpus_username(session, username)
    if existing is not None:
        raise ConflictError("A user with that corpus username already exists.")
    user = User(
        name=str(payload["name"]).strip(),
        corpus_username=username,
        email=(str(payload.get("email") or "").strip() or None),
        institution_id=(str(payload.get("institution_id") or "").strip() or None),
        institution_name=(str(payload.get("institution_name") or "").strip() or None),
        gitlab_username=(str(payload.get("gitlab_username") or "").strip() or None),
        global_username=(str(payload.get("global_username") or "").strip() or None),
        global_email=(str(payload.get("global_email") or "").strip() or None),
        date_of_joining=(str(payload.get("date_of_joining") or "").strip() or None),
        role=str(payload.get("role") or "intern").strip() or "intern",
        batch_id=payload.get("batch_id"),
    )
    session.add(user)
    session.flush()
    return user_to_dict(user)


def get_user_by_username(session: Session, username: str) -> dict | None:
    user = session.scalar(
        select(User)
        .options(selectinload(User.batch), selectinload(User.team))
        .where(or_(User.gitlab_username == username, User.corpus_username == username))
    )
    return user_to_dict(user) if user else None


def get_users_by_usernames(session: Session, usernames: list[str]) -> dict[str, dict]:
    """Fetch multiple users in a single query, keyed by gitlab_username."""
    if not usernames:
        return {}
    rows = session.scalars(
        select(User)
        .options(selectinload(User.batch), selectinload(User.team))
        .where(User.gitlab_username.in_(usernames))
    ).all()
    return {u.gitlab_username: user_to_dict(u) for u in rows if u.gitlab_username}


def get_member_by_username(session: Session, username: str) -> dict | None:
    return get_user_by_username(session, username)


_PROFILE_FIELDS = [
    ("email", "Email"),
    ("institution_id", "Institution ID"),
    ("institution_name", "Institution Name"),
    ("gitlab_username", "GitLab Username"),
    ("global_username", "Global Username"),
    ("global_email", "Global Email"),
    ("date_of_joining", "Date of Joining"),
]


def _profile_completion(user: User, corpus_profile: dict[str, Any] | None = None) -> tuple[list[str], int]:
    """Return (missing_field_names, completion_percentage) for a user."""
    missing = []

    # 1. Local-only fields
    for field, label in [
        ("gitlab_username", "GitLab Username"),
        ("global_username", "Global Username"),
        ("global_email", "Global Email"),
        ("date_of_joining", "Date of Joining"),
    ]:
        value = getattr(user, field, None)
        if not value or (isinstance(value, str) and not value.strip()):
            missing.append(label)

    # 2. Shared fields (sourcing from Corpus if local is missing)
    # Email
    email_val = getattr(user, "email", None)
    if not email_val and corpus_profile:
        email_val = corpus_profile.get("email")
    if not email_val or (isinstance(email_val, str) and not email_val.strip()):
        missing.append("Email")

    # Institution ID
    inst_id_val = getattr(user, "institution_id", None)
    if not inst_id_val and corpus_profile:
        inst_id_val = corpus_profile.get("institution_id")
    if not inst_id_val or (isinstance(inst_id_val, str) and not inst_id_val.strip()):
        missing.append("Institution ID")

    # Institution Name
    inst_name_val = getattr(user, "institution_name", None)
    if not inst_name_val and corpus_profile:
        inst_name_val = corpus_profile.get("institution_name")
    if not inst_name_val or (isinstance(inst_name_val, str) and not inst_name_val.strip()):
        missing.append("Institution Name")

    # 3. Corpus-only fields (only checked if corpus_profile is available)
    if corpus_profile:
        for key, label in [
            ("phone", "Phone Number"),
            ("gender", "Gender"),
            ("profile_picture_path", "Profile Photo"),
            ("profession", "Designation"),
            ("organisation", "Department"),
        ]:
            val = corpus_profile.get(key)
            if not val or (isinstance(val, str) and not val.strip()):
                missing.append(label)

    total_fields = 12 if corpus_profile else 7
    filled = total_fields - len(missing)
    pct = round((filled / total_fields) * 100) if total_fields > 0 else 0
    return missing, pct


def list_incomplete_profiles(
    session: Session,
    actor: User,
    *,
    batch_ids: list[int] | None = None,
    corpus_token: str | None = None,
) -> list[dict]:
    """Return users with incomplete profiles (missing mandatory fields).

    Only admins and mentors can access this. Interns are excluded.
    """
    import logging
    from concurrent.futures import ThreadPoolExecutor

    from internship_activity_tracker.domain.auth.corpus_service import fetch_user_profile

    logger = logging.getLogger(__name__)

    if actor.role not in ("admin", "mentor"):
        raise ForbiddenError("Only admins and mentors can view incomplete profiles.")

    query = (
        select(User)
        .options(selectinload(User.batch), selectinload(User.team))
        .where(User.role == "intern")
        .order_by(User.name)
    )
    if batch_ids:
        query = query.where(User.batch_id.in_(batch_ids))
    users = session.scalars(query).all()

    if actor.role == "mentor":
        allowed = {assignment.batch_id for assignment in actor.mentor_batches}
        users = [user for user in users if user.batch_id in allowed]

    # Fetch Corpus profiles concurrently if token is available
    corpus_profiles: dict[str, dict[str, Any]] = {}
    if corpus_token and users:

        def fetch_one(u: User) -> tuple[str, dict[str, Any] | None]:
            if not u.corpus_username:
                return "", None
            try:
                profile = fetch_user_profile(corpus_token, u.corpus_username)
                return u.corpus_username, profile
            except Exception as exc:
                logger.warning(f"Could not fetch Corpus profile for {u.corpus_username}: {exc}")
                return u.corpus_username, None

        with ThreadPoolExecutor(max_workers=min(10, len(users))) as executor:
            for username, profile in executor.map(fetch_one, users):
                if username and profile:
                    corpus_profiles[username] = profile

    results = []
    for user in users:
        corpus_profile = corpus_profiles.get(user.corpus_username) if user.corpus_username else None
        missing, pct = _profile_completion(user, corpus_profile)
        if missing:
            results.append(
                {
                    "user": user_to_dict(user),
                    "missing_fields": missing,
                    "completion_pct": pct,
                }
            )

    results.sort(key=lambda r: int(r["completion_pct"]))
    return results
