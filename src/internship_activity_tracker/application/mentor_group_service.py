from __future__ import annotations

from datetime import date

from sqlalchemy import select
from sqlalchemy.orm import Session, selectinload

from internship_activity_tracker.application.access import can_access_batch, require_admin
from internship_activity_tracker.application.exceptions import ConflictError, ForbiddenError, NotFoundError
from internship_activity_tracker.application.serializers import mentor_group_to_dict
from internship_activity_tracker.infrastructure.models import Batch, MentorGroup, MentorGroupMember, User


def _load_group(session: Session, group_id: int) -> MentorGroup:
    group = session.scalar(
        select(MentorGroup)
        .options(
            selectinload(MentorGroup.mentor),
            selectinload(MentorGroup.batch),
            selectinload(MentorGroup.members).selectinload(MentorGroupMember.user).selectinload(User.batch),
            selectinload(MentorGroup.members).selectinload(MentorGroupMember.user).selectinload(User.team),
            selectinload(MentorGroup.members).selectinload(MentorGroupMember.user).selectinload(User.mentor_batches),
            selectinload(MentorGroup.members).selectinload(MentorGroupMember.user).selectinload(User.work_location),
        )
        .where(MentorGroup.id == group_id)
    )
    if group is None:
        raise NotFoundError("Mentor group not found.")
    return group


def _require_owner_or_admin(actor: User, group: MentorGroup) -> None:
    if actor.role == "admin":
        return
    if actor.role != "mentor" or group.mentor_id != actor.id:
        raise ForbiddenError("You do not have permission to modify this group.")


def create_group(
    session: Session,
    actor: User,
    name: str,
    batch_id: int,
    intern_ids: list[int],
    mentor_id: int | None = None,
) -> dict:
    if actor.role not in ("mentor", "admin"):
        raise ForbiddenError("Only mentors and admins can create groups.")
    name = name.strip()
    if not name:
        raise ConflictError("Group name cannot be empty.")
    if len(name) > 50:
        raise ConflictError("Group name cannot exceed 50 characters.")
    if not intern_ids:
        raise ConflictError("A group must have at least one intern.")

    batch = session.get(Batch, batch_id)
    if batch is None:
        raise NotFoundError("Batch not found.")
    if not can_access_batch(session, actor, batch_id):
        raise ForbiddenError("You do not have access to this batch.")

    # Admin can create on behalf of another user; validate target user exists and has batch access
    if mentor_id is not None and mentor_id != actor.id:
        if actor.role != "admin":
            raise ForbiddenError("Only admins can create groups on behalf of others.")
        target = session.get(User, mentor_id)
        if target is None:
            raise NotFoundError(f"User {mentor_id} not found.")
        if not can_access_batch(session, target, batch_id):
            raise ForbiddenError("Target user does not have access to this batch.")
    else:
        mentor_id = actor.id

    # Unique name check per (mentor, batch)
    existing = session.scalar(
        select(MentorGroup).where(
            MentorGroup.mentor_id == mentor_id,
            MentorGroup.batch_id == batch_id,
            MentorGroup.name == name,
        )
    )
    if existing is not None:
        raise ConflictError(f"You already have a group named '{name}' in this batch.")

    # Validate all interns exist and belong to this batch
    for uid in intern_ids:
        intern = session.get(User, uid)
        if intern is None:
            raise NotFoundError(f"User {uid} not found.")
        if intern.batch_id != batch_id:
            raise ConflictError(f"User '{intern.name}' does not belong to this batch.")

    group = MentorGroup(
        name=name,
        mentor_id=mentor_id,
        batch_id=batch_id,
        created_at=date.today(),
    )
    session.add(group)
    session.flush()

    seen: set[int] = set()
    for uid in intern_ids:
        if uid in seen:
            continue
        seen.add(uid)
        session.add(MentorGroupMember(group_id=group.id, user_id=uid))
    session.flush()

    return mentor_group_to_dict(_load_group(session, group.id))


def list_groups(session: Session, actor: User, batch_id: int | None = None) -> list[dict]:
    if actor.role not in ("mentor", "admin"):
        raise ForbiddenError("Only mentors and admins can view groups.")

    query = (
        select(MentorGroup)
        .options(
            selectinload(MentorGroup.mentor),
            selectinload(MentorGroup.batch),
            selectinload(MentorGroup.members).selectinload(MentorGroupMember.user).selectinload(User.batch),
            selectinload(MentorGroup.members).selectinload(MentorGroupMember.user).selectinload(User.team),
            selectinload(MentorGroup.members).selectinload(MentorGroupMember.user).selectinload(User.mentor_batches),
            selectinload(MentorGroup.members).selectinload(MentorGroupMember.user).selectinload(User.work_location),
        )
        .where(MentorGroup.mentor_id == actor.id)
        .order_by(MentorGroup.batch_id, MentorGroup.name)
    )
    if batch_id is not None:
        query = query.where(MentorGroup.batch_id == batch_id)

    groups = session.scalars(query).all()
    return [mentor_group_to_dict(g) for g in groups]


def admin_list_all_groups(session: Session, actor: User, batch_id: int | None = None) -> list[dict]:
    require_admin(actor)
    query = (
        select(MentorGroup)
        .options(
            selectinload(MentorGroup.mentor),
            selectinload(MentorGroup.batch),
            selectinload(MentorGroup.members).selectinload(MentorGroupMember.user).selectinload(User.batch),
            selectinload(MentorGroup.members).selectinload(MentorGroupMember.user).selectinload(User.team),
            selectinload(MentorGroup.members).selectinload(MentorGroupMember.user).selectinload(User.mentor_batches),
            selectinload(MentorGroup.members).selectinload(MentorGroupMember.user).selectinload(User.work_location),
        )
        .order_by(MentorGroup.mentor_id, MentorGroup.batch_id, MentorGroup.name)
    )
    if batch_id is not None:
        query = query.where(MentorGroup.batch_id == batch_id)
    groups = session.scalars(query).all()
    return [mentor_group_to_dict(g) for g in groups]


def get_group(session: Session, actor: User, group_id: int) -> dict:
    if actor.role not in ("mentor", "admin"):
        raise ForbiddenError("Only mentors and admins can view groups.")
    group = _load_group(session, group_id)
    if actor.role == "mentor" and group.mentor_id != actor.id:
        raise ForbiddenError("You do not have access to this group.")
    return mentor_group_to_dict(group)


def update_group(
    session: Session,
    actor: User,
    group_id: int,
    name: str | None = None,
    intern_ids: list[int] | None = None,
) -> dict:
    group = _load_group(session, group_id)
    _require_owner_or_admin(actor, group)

    if name is not None:
        name = name.strip()
        if not name:
            raise ConflictError("Group name cannot be empty.")
        if len(name) > 50:
            raise ConflictError("Group name cannot exceed 50 characters.")
        if name != group.name:
            conflict = session.scalar(
                select(MentorGroup).where(
                    MentorGroup.mentor_id == group.mentor_id,
                    MentorGroup.batch_id == group.batch_id,
                    MentorGroup.name == name,
                    MentorGroup.id != group_id,
                )
            )
            if conflict is not None:
                raise ConflictError(f"You already have a group named '{name}' in this batch.")
        group.name = name

    if intern_ids is not None:
        if not intern_ids:
            raise ConflictError("A group must have at least one intern.")

        # Validate interns
        for uid in intern_ids:
            intern = session.get(User, uid)
            if intern is None:
                raise NotFoundError(f"User {uid} not found.")
            if intern.batch_id != group.batch_id:
                raise ConflictError(f"User '{intern.name}' does not belong to this batch.")

        # Replace member list
        for member in list(group.members):
            session.delete(member)
        session.flush()

        seen: set[int] = set()
        for uid in intern_ids:
            if uid in seen:
                continue
            seen.add(uid)
            session.add(MentorGroupMember(group_id=group.id, user_id=uid))

    session.flush()
    session.expire(group, attribute_names=["members"])
    return mentor_group_to_dict(_load_group(session, group_id))


def delete_group(session: Session, actor: User, group_id: int) -> None:
    group = _load_group(session, group_id)
    _require_owner_or_admin(actor, group)
    session.delete(group)


def remove_intern_from_all_groups_in_batch(session: Session, user_id: int, batch_id: int) -> None:
    """Remove an intern from all mentor groups belonging to a given batch.
    Called automatically when the intern is moved to a different batch.
    Groups with 0 remaining members are auto-deleted.
    """
    memberships = session.scalars(
        select(MentorGroupMember)
        .join(MentorGroup, MentorGroupMember.group_id == MentorGroup.id)
        .where(MentorGroupMember.user_id == user_id, MentorGroup.batch_id == batch_id)
    ).all()

    affected_group_ids = {m.group_id for m in memberships}
    for membership in memberships:
        session.delete(membership)
    session.flush()

    # Auto-delete any groups that are now empty
    for gid in affected_group_ids:
        remaining = session.scalar(select(MentorGroupMember).where(MentorGroupMember.group_id == gid))
        if remaining is None:
            empty_group = session.get(MentorGroup, gid)
            if empty_group is not None:
                session.delete(empty_group)
