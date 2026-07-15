from __future__ import annotations

from datetime import date, timedelta

from internship_activity_tracker.infrastructure.models import (
    Batch,
    MentorBatch,
    MentorGroup,
    Milestone,
    MilestoneTask,
    Team,
    TeamMembership,
    User,
)


def batch_to_dict(batch: Batch) -> dict:
    return {
        "id": batch.id,
        "name": batch.name,
        "start_date": batch.start_date or "",
        "end_date": batch.end_date or "",
        "team_count": len(batch.teams),
        "member_count": len(batch.users),
        "team_change_enabled": batch.team_change_enabled,
    }


def team_to_dict(team: Team) -> dict:
    return {
        "id": team.id,
        "name": team.name,
        "batch_id": team.batch_id,
        "batch_name": team.batch.name if team.batch else "",
        "start_date": team.start_date,
        "end_date": team.end_date or "",
        "created_by": team.created_by,
        "member_count": len(team.members),
        "is_active": team.end_date is None,
    }


def user_to_dict(user: User) -> dict:
    return {
        "id": user.id,
        "name": user.name,
        "corpus_username": user.corpus_username,
        "email": user.email or "",
        "institution_id": user.institution_id or "",
        "institution_name": user.institution_name or "",
        "gitlab_username": user.gitlab_username or "",
        "global_username": user.global_username or "",
        "global_email": user.global_email or "",
        "date_of_joining": user.date_of_joining or "",
        "role": user.role,
        "team_id": user.team_id,
        "team_name": user.team.name if user.team else "",
        "batch_id": user.batch_id,
        "batch_name": user.batch.name if user.batch else "",
        "mentor_batch_ids": [assignment.batch_id for assignment in user.mentor_batches],
    }


def membership_to_dict(membership: TeamMembership) -> dict:
    return {
        "id": membership.id,
        "user_id": membership.user_id,
        "user_name": membership.user.name if membership.user else "",
        "user_corpus_username": membership.user.corpus_username if membership.user else "",
        "team_id": membership.team_id,
        "team_name": membership.team.name if membership.team else "",
        "joined_at": membership.joined_at,
        "left_at": membership.left_at or "",
    }


def mentor_group_to_dict(group: MentorGroup) -> dict:
    return {
        "id": group.id,
        "name": group.name,
        "mentor_id": group.mentor_id,
        "mentor_name": group.mentor.name if group.mentor else "",
        "mentor_username": group.mentor.corpus_username if group.mentor else "",
        "batch_id": group.batch_id,
        "batch_name": group.batch.name if group.batch else "",
        "created_at": str(group.created_at),
        "intern_ids": [m.user_id for m in group.members],
        "interns": [user_to_dict(m.user) for m in group.members if m.user],
    }


def mentor_access_to_dict(assignment: MentorBatch) -> dict:
    return {
        "id": assignment.id,
        "mentor_id": assignment.mentor_id,
        "mentor_name": assignment.mentor.name if assignment.mentor else "",
        "mentor_username": assignment.mentor.corpus_username if assignment.mentor else "",
        "batch_id": assignment.batch_id,
        "batch_name": assignment.batch.name if assignment.batch else "",
    }


def _dt_to_str(value) -> str:
    return value.isoformat() if value else ""


def _milestone_metrics(milestone: Milestone) -> dict:
    total = len(milestone.tasks)
    completed = sum(1 for task in milestone.tasks if task.status == "completed")
    percentage = round((completed / total) * 100) if total else 0
    complete = total > 0 and completed == total
    today = date.today()
    latest_completed_at = max((task.completed_at for task in milestone.tasks if task.completed_at), default=None)
    overdue = today > milestone.due_date and not complete
    at_risk = (
        not complete
        and not overdue
        and milestone.due_date >= today
        and milestone.due_date <= today + timedelta(days=2)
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
        "total_tasks": total,
        "completed_tasks": completed,
        "completion_percentage": percentage,
        "deadline_status": deadline_status,
        "overdue": overdue,
        "at_risk": at_risk,
    }


def milestone_task_to_dict(task: MilestoneTask) -> dict:
    deadline_status = "On Track"
    if task.status == "completed" and task.completed_at and task.milestone:
        deadline_status = "On Time" if task.completed_at.date() <= task.milestone.due_date else "Late"
    elif task.milestone and task.status != "completed" and date.today() > task.milestone.due_date:
        deadline_status = "Overdue"

    return {
        "id": task.id,
        "milestone_id": task.milestone_id,
        "title": task.title,
        "description": task.description or "",
        "assigned_to": task.assigned_to,
        "assigned_to_name": task.assignee.name if task.assignee else "",
        "estimated_hours": task.estimated_hours,
        "status": task.status,
        "completed_at": _dt_to_str(task.completed_at),
        "deadline_status": deadline_status,
        "created_at": _dt_to_str(task.created_at),
        "updated_at": _dt_to_str(task.updated_at),
    }


def milestone_to_dict(milestone: Milestone, *, include_tasks: bool = False) -> dict:
    metrics = _milestone_metrics(milestone)
    data = {
        "id": milestone.id,
        "title": milestone.title,
        "description": milestone.description or "",
        "week_number": milestone.week_number,
        "start_date": milestone.start_date.isoformat(),
        "due_date": milestone.due_date.isoformat(),
        "batch_id": milestone.batch_id,
        "batch_name": milestone.batch.name if milestone.batch else "",
        "team_id": milestone.team_id,
        "team_name": milestone.team.name if milestone.team else "",
        "status": milestone.status,
        "created_at": _dt_to_str(milestone.created_at),
        "updated_at": _dt_to_str(milestone.updated_at),
        **metrics,
    }
    if include_tasks:
        data["tasks"] = [milestone_task_to_dict(task) for task in sorted(milestone.tasks, key=lambda item: item.id)]
    return data
