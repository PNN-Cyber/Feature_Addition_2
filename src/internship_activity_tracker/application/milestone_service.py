from __future__ import annotations

from collections import defaultdict
from datetime import date, datetime, timedelta, timezone
from typing import Iterable

from sqlalchemy import select
from sqlalchemy.orm import Session, selectinload

from internship_activity_tracker.application.access import can_access_batch, require_role
from internship_activity_tracker.application.exceptions import ConflictError, ForbiddenError, NotFoundError
from internship_activity_tracker.application.serializers import milestone_task_to_dict, milestone_to_dict
from internship_activity_tracker.infrastructure.models import Batch, Milestone, MilestoneTask, Team, User

MILESTONE_STATUSES = {"active", "closed"}
TASK_STATUSES = {"pending", "in_progress", "completed"}
UNSET = object()


def _now() -> datetime:
    return datetime.now(timezone.utc)


def _today() -> date:
    return date.today()


def _require_manager(actor: User) -> None:
    require_role(actor, "mentor", "admin")


def _ensure_batch_access(session: Session, actor: User, batch_id: int) -> None:
    if not can_access_batch(session, actor, batch_id):
        raise ForbiddenError("You do not have access to this batch.")


def _get_batch(session: Session, actor: User, batch_id: int) -> Batch:
    batch = session.get(Batch, batch_id)
    if batch is None:
        raise NotFoundError("Batch not found.")
    _ensure_batch_access(session, actor, batch_id)
    return batch


def _validate_title(title: str | None, *, label: str = "Title") -> str:
    clean = (title or "").strip()
    if not clean:
        raise ConflictError(f"{label} cannot be empty.")
    return clean


def _validate_milestone_status(status: str) -> None:
    if status not in MILESTONE_STATUSES:
        raise ConflictError("Milestone status must be active or closed.")


def _validate_task_status(status: str) -> None:
    if status not in TASK_STATUSES:
        raise ConflictError("Task status must be pending, in_progress, or completed.")


def _validate_dates(start_date: date, due_date: date) -> None:
    if due_date < start_date:
        raise ConflictError("Due date cannot be before start date.")


def _ensure_team_scope(session: Session, batch_id: int, team_id: int | None) -> None:
    if team_id is None:
        return
    team = session.get(Team, team_id)
    if team is None:
        raise NotFoundError("Team not found.")
    if team.batch_id != batch_id:
        raise ConflictError("Team does not belong to the selected batch.")


def _ensure_intern_scope(session: Session, batch_id: int, team_id: int | None, intern_id: int) -> User:
    intern = session.get(User, intern_id)
    if intern is None:
        raise NotFoundError("Assigned intern not found.")
    if intern.role != "intern":
        raise ConflictError("Tasks can only be assigned to interns.")
    if intern.batch_id != batch_id:
        raise ConflictError("Assigned intern does not belong to this milestone's batch.")
    if team_id is not None and intern.team_id != team_id:
        raise ConflictError("Assigned intern does not belong to this milestone's team.")
    return intern


def _duplicate_query(
    session: Session,
    *,
    title: str,
    batch_id: int,
    team_id: int | None,
    week_number: int | None,
    start_date: date,
    exclude_id: int | None = None,
):
    query = select(Milestone).where(
        Milestone.title == title,
        Milestone.batch_id == batch_id,
        Milestone.team_id.is_(None) if team_id is None else Milestone.team_id == team_id,
    )
    if week_number is None:
        query = query.where(Milestone.week_number.is_(None), Milestone.start_date == start_date)
    else:
        query = query.where(Milestone.week_number == week_number)
    if exclude_id is not None:
        query = query.where(Milestone.id != exclude_id)
    return session.scalar(query)


def _ensure_unique_milestone(
    session: Session,
    *,
    title: str,
    batch_id: int,
    team_id: int | None,
    week_number: int | None,
    start_date: date,
    exclude_id: int | None = None,
) -> None:
    existing = _duplicate_query(
        session,
        title=title,
        batch_id=batch_id,
        team_id=team_id,
        week_number=week_number,
        start_date=start_date,
        exclude_id=exclude_id,
    )
    if existing is not None:
        raise ConflictError("A milestone with that title already exists for the same week.")


def _milestone_options():
    return (
        selectinload(Milestone.tasks).selectinload(MilestoneTask.assignee),
        selectinload(Milestone.batch),
        selectinload(Milestone.team),
    )


def _get_milestone_model(session: Session, actor: User, milestone_id: int) -> Milestone:
    milestone = session.scalar(select(Milestone).options(*_milestone_options()).where(Milestone.id == milestone_id))
    if milestone is None:
        raise NotFoundError("Milestone not found.")
    _ensure_batch_access(session, actor, milestone.batch_id)
    return milestone


def _get_task_model(session: Session, actor: User, task_id: int, *, allow_assignee: bool = False) -> MilestoneTask:
    task = session.scalar(
        select(MilestoneTask)
        .options(
            selectinload(MilestoneTask.assignee),
            selectinload(MilestoneTask.milestone).selectinload(Milestone.batch),
            selectinload(MilestoneTask.milestone).selectinload(Milestone.team),
            selectinload(MilestoneTask.milestone).selectinload(Milestone.tasks),
        )
        .where(MilestoneTask.id == task_id)
    )
    if task is None:
        raise NotFoundError("Task not found.")
    if allow_assignee and actor.role == "intern" and task.assigned_to == actor.id:
        return task
    _ensure_batch_access(session, actor, task.milestone.batch_id)
    return task


def _assigned_completion(tasks: Iterable[MilestoneTask]) -> tuple[int, int, int]:
    task_list = list(tasks)
    total = len(task_list)
    completed = sum(1 for task in task_list if task.status == "completed")
    percentage = round((completed / total) * 100) if total else 0
    return completed, total, percentage


def calculate_milestone_metrics(milestone: Milestone, *, today: date | None = None) -> dict:
    current_day = today or _today()
    completed, total, percentage = _assigned_completion(milestone.tasks)
    complete = total > 0 and completed == total
    latest_completed_at = max((task.completed_at for task in milestone.tasks if task.completed_at), default=None)
    overdue = current_day > milestone.due_date and not complete
    at_risk = (
        not complete
        and not overdue
        and milestone.due_date >= current_day
        and milestone.due_date <= current_day + timedelta(days=2)
        and percentage < 70
    )

    if complete and latest_completed_at:
        deadline_status = "On Time" if latest_completed_at.date() <= milestone.due_date else "Late"
    elif overdue:
        deadline_status = "Overdue"
    elif at_risk:
        deadline_status = "At Risk"
    else:
        deadline_status = "On Track"

    return {
        "completed_tasks": completed,
        "total_tasks": total,
        "completion_percentage": percentage,
        "deadline_status": deadline_status,
        "overdue": overdue,
        "at_risk": at_risk,
    }


def list_milestones(
    session: Session,
    actor: User,
    *,
    batch_id: int | None = None,
    team_id: int | None = None,
    status: str | None = None,
) -> list[dict]:
    query = select(Milestone).options(*_milestone_options()).order_by(Milestone.start_date.desc(), Milestone.title)
    if batch_id is not None:
        _get_batch(session, actor, batch_id)
        query = query.where(Milestone.batch_id == batch_id)
    if team_id is not None:
        query = query.where(Milestone.team_id == team_id)
    if status is not None:
        _validate_milestone_status(status)
        query = query.where(Milestone.status == status)

    milestones = session.scalars(query).all()
    if actor.role == "admin":
        visible = milestones
    elif actor.role == "mentor":
        allowed = {assignment.batch_id for assignment in actor.mentor_batches}
        visible = [milestone for milestone in milestones if milestone.batch_id in allowed]
    else:
        visible = [milestone for milestone in milestones if milestone.batch_id == actor.batch_id]
    return [milestone_to_dict(milestone) for milestone in visible]


def get_milestone(session: Session, actor: User, milestone_id: int) -> dict:
    return milestone_to_dict(_get_milestone_model(session, actor, milestone_id), include_tasks=True)


def create_milestone(
    session: Session,
    actor: User,
    *,
    title: str,
    description: str | None,
    week_number: int | None,
    start_date: date,
    due_date: date,
    batch_id: int,
    team_id: int | None,
    status: str = "active",
) -> dict:
    _require_manager(actor)
    clean_title = _validate_title(title)
    _validate_dates(start_date, due_date)
    _validate_milestone_status(status)
    _get_batch(session, actor, batch_id)
    _ensure_team_scope(session, batch_id, team_id)
    _ensure_unique_milestone(
        session,
        title=clean_title,
        batch_id=batch_id,
        team_id=team_id,
        week_number=week_number,
        start_date=start_date,
    )

    milestone = Milestone(
        title=clean_title,
        description=(description or "").strip() or None,
        week_number=week_number,
        start_date=start_date,
        due_date=due_date,
        batch_id=batch_id,
        team_id=team_id,
        status=status,
    )
    session.add(milestone)
    session.flush()
    return milestone_to_dict(milestone)


def update_milestone(
    session: Session,
    actor: User,
    milestone_id: int,
    *,
    title=UNSET,
    description=UNSET,
    week_number=UNSET,
    start_date=UNSET,
    due_date=UNSET,
    batch_id=UNSET,
    team_id=UNSET,
    status=UNSET,
) -> dict:
    _require_manager(actor)
    milestone = _get_milestone_model(session, actor, milestone_id)
    next_title = _validate_title(title) if title is not UNSET and title is not None else milestone.title
    next_start = start_date if start_date is not UNSET and start_date is not None else milestone.start_date
    next_due = due_date if due_date is not UNSET and due_date is not None else milestone.due_date
    next_batch_id = batch_id if batch_id is not UNSET and batch_id is not None else milestone.batch_id
    next_team_id = team_id if team_id is not UNSET else milestone.team_id
    next_week = week_number if week_number is not UNSET else milestone.week_number
    next_status = status if status is not UNSET and status is not None else milestone.status

    _validate_dates(next_start, next_due)
    _validate_milestone_status(next_status)
    _get_batch(session, actor, next_batch_id)
    _ensure_team_scope(session, next_batch_id, next_team_id)
    _ensure_unique_milestone(
        session,
        title=next_title,
        batch_id=next_batch_id,
        team_id=next_team_id,
        week_number=next_week,
        start_date=next_start,
        exclude_id=milestone.id,
    )

    for task in milestone.tasks:
        _ensure_intern_scope(session, next_batch_id, next_team_id, task.assigned_to)

    milestone.title = next_title
    if description is not UNSET:
        milestone.description = description.strip() or None if description is not None else None
    milestone.week_number = next_week
    milestone.start_date = next_start
    milestone.due_date = next_due
    milestone.batch_id = next_batch_id
    milestone.team_id = next_team_id
    milestone.status = next_status
    session.flush()
    return milestone_to_dict(milestone, include_tasks=True)


def delete_milestone(session: Session, actor: User, milestone_id: int) -> None:
    _require_manager(actor)
    milestone = _get_milestone_model(session, actor, milestone_id)
    session.delete(milestone)
    session.flush()


def close_milestone(session: Session, actor: User, milestone_id: int) -> dict:
    _require_manager(actor)
    milestone = _get_milestone_model(session, actor, milestone_id)
    milestone.status = "closed"
    session.flush()
    return milestone_to_dict(milestone, include_tasks=True)


def list_tasks(session: Session, actor: User, milestone_id: int) -> list[dict]:
    milestone = _get_milestone_model(session, actor, milestone_id)
    return [milestone_task_to_dict(task) for task in sorted(milestone.tasks, key=lambda item: item.id)]


def create_task(
    session: Session,
    actor: User,
    milestone_id: int,
    *,
    title: str,
    description: str | None,
    assigned_to: int,
    estimated_hours: int | None,
    status: str = "pending",
) -> dict:
    _require_manager(actor)
    milestone = _get_milestone_model(session, actor, milestone_id)
    clean_title = _validate_title(title)
    _validate_task_status(status)
    _ensure_intern_scope(session, milestone.batch_id, milestone.team_id, assigned_to)
    completed_at = _now() if status == "completed" else None

    task = MilestoneTask(
        milestone_id=milestone.id,
        title=clean_title,
        description=(description or "").strip() or None,
        assigned_to=assigned_to,
        estimated_hours=estimated_hours,
        status=status,
        completed_at=completed_at,
    )
    session.add(task)
    session.flush()
    return milestone_task_to_dict(task)


def update_task(
    session: Session,
    actor: User,
    task_id: int,
    *,
    title=UNSET,
    description=UNSET,
    assigned_to=UNSET,
    estimated_hours=UNSET,
    status=UNSET,
) -> dict:
    _require_manager(actor)
    task = _get_task_model(session, actor, task_id)

    if title is not UNSET and title is not None:
        task.title = _validate_title(title)
    if description is not UNSET:
        task.description = description.strip() or None if description is not None else None
    if assigned_to is not UNSET and assigned_to is not None:
        _ensure_intern_scope(session, task.milestone.batch_id, task.milestone.team_id, assigned_to)
        task.assigned_to = assigned_to
    if estimated_hours is not UNSET:
        task.estimated_hours = estimated_hours
    if status is not UNSET and status is not None:
        _apply_task_status(task, status)
    session.flush()
    return milestone_task_to_dict(task)


def delete_task(session: Session, actor: User, task_id: int) -> None:
    _require_manager(actor)
    task = _get_task_model(session, actor, task_id)
    if task in task.milestone.tasks:
        task.milestone.tasks.remove(task)
    session.delete(task)
    session.flush()


def _apply_task_status(task: MilestoneTask, status: str) -> None:
    _validate_task_status(status)
    task.status = status
    task.completed_at = _now() if status == "completed" else None


def change_task_status(session: Session, actor: User, task_id: int, *, status: str) -> dict:
    if actor.role == "intern":
        task = _get_task_model(session, actor, task_id, allow_assignee=True)
        if task.assigned_to != actor.id:
            raise ForbiddenError("You can only update tasks assigned to you.")
    else:
        task = _get_task_model(session, actor, task_id)
    _apply_task_status(task, status)
    session.flush()
    return milestone_task_to_dict(task)


def dashboard(session: Session, actor: User) -> dict:
    milestones = session.scalars(select(Milestone).options(*_milestone_options()).order_by(Milestone.start_date)).all()
    if actor.role == "admin":
        visible = milestones
    elif actor.role == "mentor":
        allowed = {assignment.batch_id for assignment in actor.mentor_batches}
        visible = [milestone for milestone in milestones if milestone.batch_id in allowed]
    else:
        visible = [milestone for milestone in milestones if milestone.batch_id == actor.batch_id]

    total = len(visible)
    metrics = [calculate_milestone_metrics(milestone) for milestone in visible]
    task_total = sum(item["total_tasks"] for item in metrics)
    task_completed = sum(item["completed_tasks"] for item in metrics)

    weekly_rows = []
    for milestone, item in zip(visible, metrics, strict=False):
        weekly_rows.append(
            {
                "week_number": milestone.week_number,
                "start_date": milestone.start_date.isoformat(),
                "due_date": milestone.due_date.isoformat(),
                "completed_tasks": item["completed_tasks"],
                "total_tasks": item["total_tasks"],
                "completion_percentage": item["completion_percentage"],
            }
        )

    intern_tasks: dict[int, list[MilestoneTask]] = defaultdict(list)
    for milestone in visible:
        for task in milestone.tasks:
            intern_tasks[task.assigned_to].append(task)

    intern_performance = []
    for intern_id, tasks in sorted(intern_tasks.items()):
        completed, intern_total, percentage = _assigned_completion(tasks)
        overdue = False
        at_risk = False
        late = False
        on_time_complete = intern_total > 0 and completed == intern_total
        intern_name = ""
        for task in tasks:
            intern_name = task.assignee.name if task.assignee else intern_name
            milestone = task.milestone
            if task.status != "completed" and _today() > milestone.due_date:
                overdue = True
            if task.status != "completed" and milestone.due_date <= _today() + timedelta(days=2) and percentage < 70:
                at_risk = True
            if task.completed_at and task.completed_at.date() > milestone.due_date:
                late = True

        if overdue:
            deadline_status = "Overdue"
        elif at_risk:
            deadline_status = "At Risk"
        elif late:
            deadline_status = "Late"
        elif on_time_complete:
            deadline_status = "On Time"
        else:
            deadline_status = "On Track"

        intern_performance.append(
            {
                "intern_id": intern_id,
                "intern_name": intern_name,
                "completed_tasks": completed,
                "total_tasks": intern_total,
                "completion_percentage": percentage,
                "deadline_status": deadline_status,
                "overdue": overdue,
            }
        )

    return {
        "total_milestones": total,
        "open_milestones": sum(1 for milestone in visible if milestone.status == "active"),
        "closed_milestones": sum(1 for milestone in visible if milestone.status == "closed"),
        "overdue_milestones": sum(1 for item in metrics if item["overdue"]),
        "completion_percentage": round((task_completed / task_total) * 100) if task_total else 0,
        "weekly_progress": weekly_rows,
        "intern_performance": intern_performance,
    }
