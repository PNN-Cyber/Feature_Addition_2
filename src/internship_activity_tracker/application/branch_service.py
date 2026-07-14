from __future__ import annotations

from sqlalchemy import select
from sqlalchemy.orm import Session

from internship_activity_tracker.application.access import require_admin
from internship_activity_tracker.application.exceptions import ConflictError, NotFoundError
from internship_activity_tracker.application.serializers import branch_to_dict
from internship_activity_tracker.infrastructure.models import Branch, User


def list_branches(session: Session, *, degree_id: int | None = None, active: bool | None = None) -> list[dict]:
    query = select(Branch)
    if degree_id is not None:
        query = query.where(Branch.degree_id == degree_id)
    if active is not None:
        query = query.where(Branch.active == active)
    rows = session.scalars(query.order_by(Branch.name)).all()
    return [branch_to_dict(row) for row in rows]


def _resolve_branch_id(session: Session, branch_id: int | None) -> int | None:
    if branch_id is None:
        return None
    branch = session.get(Branch, branch_id)
    if branch is None:
        raise NotFoundError("Branch not found.")
    return branch.id


def create_branch(session: Session, actor: User, *, degree_id: int, name: str, active: bool = True) -> dict:
    require_admin(actor)
    # Validate degree exists
    from internship_activity_tracker.infrastructure.models import Degree

    degree_obj = session.get(Degree, degree_id)
    if degree_obj is None:
        raise NotFoundError("Degree not found.")
    clean_name = name.strip()
    if not clean_name:
        raise ConflictError("Branch name cannot be empty.")
    existing = session.scalar(select(Branch).where(Branch.name == clean_name, Branch.degree_id == degree_id))
    if existing:
        raise ConflictError("A branch with that name already exists for this degree.")
    branch = Branch(degree_id=degree_id, name=clean_name, active=active)
    session.add(branch)
    session.flush()
    return branch_to_dict(branch)


def update_branch(
    session: Session,
    actor: User,
    branch_id: int,
    *,
    name: str | None = None,
    active: bool | None = None,
) -> dict:
    require_admin(actor)
    branch = session.get(Branch, branch_id)
    if branch is None:
        raise NotFoundError("Branch not found.")
    if name is not None:
        clean_name = name.strip()
        if not clean_name:
            raise ConflictError("Branch name cannot be empty.")
        existing = session.scalar(
            select(Branch).where(
                Branch.name == clean_name, Branch.degree_id == branch.degree_id, Branch.id != branch.id
            )
        )
        if existing:
            raise ConflictError("A branch with that name already exists for this degree.")
        branch.name = clean_name
    if active is not None:
        branch.active = active
    session.flush()
    return branch_to_dict(branch)


def delete_branch(session: Session, actor: User, branch_id: int) -> None:
    require_admin(actor)
    branch = session.get(Branch, branch_id)
    if branch is None:
        raise NotFoundError("Branch not found.")
    assigned_user = session.scalar(select(User).where(User.branch_id == branch_id))
    if assigned_user:
        raise ConflictError("Branch cannot be deleted while users are assigned to it.")
    session.delete(branch)
    session.flush()
