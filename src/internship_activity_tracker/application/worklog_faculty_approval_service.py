from __future__ import annotations

from collections import defaultdict
from datetime import UTC, date, datetime, timedelta

from sqlalchemy import select
from sqlalchemy.orm import Session, selectinload

from internship_activity_tracker.application.exceptions import ConflictError, ForbiddenError, NotFoundError
from internship_activity_tracker.infrastructure.models import User, WorklogDailyEntry, WorklogFacultyApproval

SELF_APPROVED_STATUSES = {"self_approved", "self-approved", "approved"}
TERMINAL_FACULTY_STATUSES = {"approved", "rejected"}


def iso_week_start(value: date) -> date:
    return value - timedelta(days=value.weekday())


def expected_week_dates(week_start_date: date) -> list[date]:
    return [week_start_date + timedelta(days=offset) for offset in range(5)]


def _require_faculty(actor: User) -> None:
    if actor.role != "faculty":
        raise ForbiddenError("Faculty access required.")


def _load_intern(session: Session, faculty: User, user_id: int) -> User:
    intern = session.scalar(
        select(User)
        .options(selectinload(User.faculty))
        .where(User.id == user_id, User.role == "intern")
    )
    if intern is None:
        raise NotFoundError("Intern not found.")
    if intern.faculty_id != faculty.id:
        raise ForbiddenError("You can only review interns assigned to you.")
    return intern


def _daily_entry_is_self_approved(entry: WorklogDailyEntry) -> bool:
    return entry.status in SELF_APPROVED_STATUSES or entry.self_approved_at is not None


def _ensure_iso_monday(week_start_date: date) -> None:
    if week_start_date.weekday() != 0:
        raise ConflictError("week_start_date must be an ISO week Monday.")


def _get_ready_daily_entries(session: Session, user_id: int, week_start_date: date) -> list[WorklogDailyEntry]:
    _ensure_iso_monday(week_start_date)
    expected_dates = set(expected_week_dates(week_start_date))
    rows = session.scalars(
        select(WorklogDailyEntry).where(
            WorklogDailyEntry.user_id == user_id,
            WorklogDailyEntry.work_date >= week_start_date,
            WorklogDailyEntry.work_date <= week_start_date + timedelta(days=6),
        )
    ).all()
    by_date = {row.work_date: row for row in rows if row.work_date in expected_dates}
    missing_dates = sorted(expected_dates - set(by_date))
    if missing_dates:
        raise ConflictError("All expected daily entries for the week must exist and be self-approved.")
    if any(not _daily_entry_is_self_approved(entry) for entry in by_date.values()):
        raise ConflictError("All expected daily entries for the week must be self-approved.")
    return [by_date[work_date] for work_date in sorted(by_date)]


def _approval_to_dict(approval: WorklogFacultyApproval) -> dict:
    return {
        "id": approval.id,
        "user_id": approval.user_id,
        "intern_name": approval.user.name if approval.user else "",
        "intern_corpus_username": approval.user.corpus_username if approval.user else "",
        "week_start_date": approval.week_start_date,
        "approved_by": approval.approved_by,
        "faculty_name": approval.approver.name if approval.approver else "",
        "status": approval.status,
        "comments": approval.comments,
        "approved_at": approval.approved_at,
    }


def list_pending_weeks(session: Session, faculty: User) -> list[dict]:
    _require_faculty(faculty)
    interns = session.scalars(
        select(User).where(User.role == "intern", User.faculty_id == faculty.id).order_by(User.name)
    ).all()
    if not interns:
        return []

    intern_by_id = {intern.id: intern for intern in interns}
    entries = session.scalars(
        select(WorklogDailyEntry)
        .where(WorklogDailyEntry.user_id.in_(intern_by_id))
        .order_by(WorklogDailyEntry.work_date)
    ).all()

    entries_by_user_week: dict[tuple[int, date], list[WorklogDailyEntry]] = defaultdict(list)
    for entry in entries:
        entries_by_user_week[(entry.user_id, iso_week_start(entry.work_date))].append(entry)

    existing_approvals = session.scalars(
        select(WorklogFacultyApproval).where(WorklogFacultyApproval.user_id.in_(intern_by_id))
    ).all()
    approval_by_user_week = {
        (approval.user_id, approval.week_start_date): approval for approval in existing_approvals
    }

    pending: list[dict] = []
    for (user_id, week_start), week_entries in entries_by_user_week.items():
        expected_dates = set(expected_week_dates(week_start))
        by_date = {entry.work_date: entry for entry in week_entries if entry.work_date in expected_dates}
        if set(by_date) != expected_dates:
            continue
        if any(not _daily_entry_is_self_approved(entry) for entry in by_date.values()):
            continue
        approval = approval_by_user_week.get((user_id, week_start))
        if approval is not None and approval.status in TERMINAL_FACULTY_STATUSES:
            continue
        intern = intern_by_id[user_id]
        pending.append(
            {
                "user_id": user_id,
                "intern_name": intern.name,
                "intern_corpus_username": intern.corpus_username,
                "week_start_date": week_start,
                "status": approval.status if approval else "pending",
                "comments": approval.comments if approval else None,
                "daily_entry_count": len(by_date),
            }
        )
    return sorted(pending, key=lambda item: (item["week_start_date"], item["intern_name"]))


def record_faculty_decision(
    session: Session,
    faculty: User,
    user_id: int,
    week_start_date: date,
    status: str,
    comments: str | None = None,
) -> dict:
    _require_faculty(faculty)
    if status not in TERMINAL_FACULTY_STATUSES:
        raise ConflictError("Status must be approved or rejected.")
    _load_intern(session, faculty, user_id)
    _get_ready_daily_entries(session, user_id, week_start_date)

    approval = session.scalar(
        select(WorklogFacultyApproval)
        .options(selectinload(WorklogFacultyApproval.user), selectinload(WorklogFacultyApproval.approver))
        .where(
            WorklogFacultyApproval.user_id == user_id,
            WorklogFacultyApproval.week_start_date == week_start_date,
        )
    )
    if approval is not None and approval.status in TERMINAL_FACULTY_STATUSES:
        raise ConflictError("This week has already been reviewed.")
    if approval is None:
        approval = WorklogFacultyApproval(user_id=user_id, week_start_date=week_start_date, approved_by=faculty.id)
        session.add(approval)
    approval.approved_by = faculty.id
    approval.status = status
    approval.comments = (comments or "").strip() or None
    approval.approved_at = datetime.now(UTC)
    session.flush()
    session.refresh(approval)
    approval = session.scalar(
        select(WorklogFacultyApproval)
        .options(selectinload(WorklogFacultyApproval.user), selectinload(WorklogFacultyApproval.approver))
        .where(WorklogFacultyApproval.id == approval.id)
    )
    return _approval_to_dict(approval)


def list_my_faculty_reviews(session: Session, intern: User) -> list[dict]:
    rows = session.scalars(
        select(WorklogFacultyApproval)
        .options(selectinload(WorklogFacultyApproval.user), selectinload(WorklogFacultyApproval.approver))
        .where(WorklogFacultyApproval.user_id == intern.id)
        .order_by(WorklogFacultyApproval.week_start_date.desc())
    ).all()
    return [_approval_to_dict(row) for row in rows]
