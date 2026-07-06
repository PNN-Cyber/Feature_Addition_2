from __future__ import annotations

from internship_activity_tracker.infrastructure.models import (
    Batch,
    MentorBatch,
    MentorGroup,
    SupervisorEvaluation,
    Team,
    TeamMembership,
    User,
)

SUPERVISOR_EVALUATION_PARAMETER_LABELS = {
    "demonstrates_organizational_skills": "Demonstrates organizational skills",
}

SUPERVISOR_EVALUATION_SUPPORTING_SIGNALS = {
    "demonstrates_organizational_skills": [
        "Worklog entry structure and consistency, including timely daily entries rather than bulk backfills.",
        "Issue and merge request hygiene, including clear titles, descriptions, labels, branch names, and task breakdown.",
        "Structured pacing through the learning curriculum when learning platform data is available.",
    ],
}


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


def supervisor_evaluation_to_dict(evaluation: SupervisorEvaluation) -> dict:
    ratings = {rating.parameter_key: rating.rating for rating in evaluation.ratings}
    score = 0.0
    if ratings:
        points = {"needs_improvement": 1, "satisfactory": 2, "good": 3, "excellent": 4}
        score = round((sum(points[rating] for rating in ratings.values()) / (len(ratings) * 4)) * 100, 2)
    return {
        "id": evaluation.id,
        "user_id": evaluation.user_id,
        "intern_name": evaluation.user.name if evaluation.user else "",
        "intern_username": evaluation.user.corpus_username if evaluation.user else "",
        "batch_id": evaluation.user.batch_id if evaluation.user else None,
        "batch_name": evaluation.user.batch.name if evaluation.user and evaluation.user.batch else "",
        "evaluated_by": evaluation.evaluated_by,
        "evaluator_name": evaluation.evaluator.name if evaluation.evaluator else "",
        "evaluator_username": evaluation.evaluator.corpus_username if evaluation.evaluator else "",
        "overall_performance": evaluation.overall_performance or "",
        "additional_comments": evaluation.additional_comments or "",
        "ratings": ratings,
        "parameter_labels": SUPERVISOR_EVALUATION_PARAMETER_LABELS,
        "supporting_signals": SUPERVISOR_EVALUATION_SUPPORTING_SIGNALS,
        "score": score,
        "evaluated_at": evaluation.evaluated_at.isoformat() if evaluation.evaluated_at else "",
    }
