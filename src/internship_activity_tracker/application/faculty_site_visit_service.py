from __future__ import annotations

from datetime import date
from typing import Any

from sqlalchemy import inspect, select, text
from sqlalchemy.orm import Session, selectinload

from internship_activity_tracker.application.exceptions import ConflictError, ForbiddenError, NotFoundError
from internship_activity_tracker.application.serializers import faculty_site_visit_to_dict
from internship_activity_tracker.infrastructure.models import FacultySiteVisit, User


def _load_visit(session: Session, visit_id: int) -> FacultySiteVisit:
    visit = session.scalar(
        select(FacultySiteVisit)
        .options(
            selectinload(FacultySiteVisit.intern).selectinload(User.batch),
            selectinload(FacultySiteVisit.faculty),
        )
        .where(FacultySiteVisit.id == visit_id)
    )
    if visit is None:
        raise NotFoundError("Faculty site visit not found.")
    return visit


def _has_approved_leave(session: Session, user_id: int, visit_date: date) -> bool:
    """Best-effort compatibility with leave tables from related issues.

    This branch does not currently define a leave ORM model. If a related leave
    table exists after merge, this query prevents approved leave from being
    flagged as an unexplained absence.
    """
    bind = session.get_bind()
    inspector = inspect(bind)
    candidates = (
        ("leave_requests", "leave_date"),
        ("leave_requests", "date"),
        ("approved_leaves", "leave_date"),
        ("approved_leaves", "date"),
        ("leaves", "leave_date"),
        ("leaves", "date"),
    )
    for table_name, date_column in candidates:
        if not inspector.has_table(table_name):
            continue
        columns = {column["name"] for column in inspector.get_columns(table_name)}
        if "user_id" not in columns or date_column not in columns:
            continue
        status_clause = "AND lower(status) = 'approved'" if "status" in columns else ""
        stmt = text(
            f"SELECT 1 FROM {table_name} "
            f"WHERE user_id = :user_id AND {date_column} = :visit_date {status_clause} LIMIT 1"
        )
        if session.execute(stmt, {"user_id": user_id, "visit_date": visit_date}).first() is not None:
            return True
    return False


def _visit_query():
    return select(FacultySiteVisit).options(
        selectinload(FacultySiteVisit.intern).selectinload(User.batch),
        selectinload(FacultySiteVisit.faculty),
    )


def _ensure_faculty_actor(actor: User) -> None:
    if actor.role not in {"mentor", "admin"}:
        raise ForbiddenError("Only faculty mentors and admins can manage site visits.")


def log_visit(
    session: Session,
    actor: User,
    *,
    user_id: int,
    visit_date: date,
    intern_present: bool,
    prior_intimation_given: bool | None = None,
    remarks: str | None = None,
) -> dict[str, Any]:
    _ensure_faculty_actor(actor)
    intern = session.get(User, user_id)
    if intern is None:
        raise NotFoundError("Intern not found.")
    if intern.role != "intern":
        raise ConflictError("Site visits can only be logged for interns.")
    if actor.role != "admin" and intern.faculty_id != actor.id:
        raise ForbiddenError("You can only log site visits for interns assigned to you.")

    has_approved_leave = False if intern_present else _has_approved_leave(session, intern.id, visit_date)
    flagged = not intern_present and prior_intimation_given is False and not has_approved_leave

    visit = FacultySiteVisit(
        user_id=intern.id,
        visited_by=actor.id,
        visit_date=visit_date,
        intern_present=intern_present,
        prior_intimation_given=prior_intimation_given,
        remarks=remarks.strip() if remarks else None,
        flagged=flagged,
    )
    session.add(visit)
    session.flush()
    return faculty_site_visit_to_dict(_load_visit(session, visit.id))


def list_visits(session: Session, actor: User, *, flagged_only: bool = False) -> list[dict[str, Any]]:
    query = _visit_query().order_by(FacultySiteVisit.visit_date.desc(), FacultySiteVisit.id.desc())
    if actor.role == "admin":
        pass
    elif actor.role == "mentor":
        query = query.where(FacultySiteVisit.visited_by == actor.id)
    elif actor.role == "intern":
        query = query.where(FacultySiteVisit.user_id == actor.id)
    else:
        raise ForbiddenError("You do not have permission to view site visits.")
    if flagged_only:
        query = query.where(FacultySiteVisit.flagged.is_(True))
    return [faculty_site_visit_to_dict(visit) for visit in session.scalars(query).all()]


def list_intern_visits(session: Session, actor: User, user_id: int) -> list[dict[str, Any]]:
    if actor.role == "intern" and actor.id != user_id:
        raise ForbiddenError("Interns can only view their own site visits.")
    if actor.role == "mentor":
        intern = session.get(User, user_id)
        if intern is None:
            raise NotFoundError("Intern not found.")
        if intern.faculty_id != actor.id:
            raise ForbiddenError("You can only view site visits for interns assigned to you.")
    elif actor.role != "admin" and actor.role != "intern":
        raise ForbiddenError("You do not have permission to view site visits.")

    query = (
        _visit_query()
        .where(FacultySiteVisit.user_id == user_id)
        .order_by(FacultySiteVisit.visit_date.desc(), FacultySiteVisit.id.desc())
    )
    return [faculty_site_visit_to_dict(visit) for visit in session.scalars(query).all()]
