from __future__ import annotations

from internship_activity_tracker.infrastructure.models import (
    Batch,
    DeadlineMissEvent,
    ImprovementPlan,
    MentorBatch,
    MentorGroup,
    SkillAssessment,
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


def skill_assessment_to_dict(assessment: SkillAssessment) -> dict:
    from app.schemas.skills import PROFICIENCY_LABELS

    return {
        "id": assessment.id,
        "user_id": assessment.user_id,
        "skill_name": assessment.skill_name,
        "phase": assessment.phase,
        "proficiency": assessment.proficiency,
        "proficiency_label": PROFICIENCY_LABELS.get(assessment.proficiency, ""),
        "assessed_by": assessment.assessed_by,
        "assessed_by_name": assessment.assessor.name if assessment.assessor else "",
        "created_at": assessment.created_at.isoformat() if assessment.created_at else "",
    }


def improvement_plan_to_dict(plan: ImprovementPlan) -> dict:
    return {
        "id": plan.id,
        "user_id": plan.user_id,
        "deadline_type": plan.deadline_type,
        "status": plan.status,
        "acknowledged_at": plan.acknowledged_at.isoformat() if plan.acknowledged_at else None,
        "corrected_at": plan.corrected_at.isoformat() if plan.corrected_at else None,
        "consecutive_ontime_threshold": plan.consecutive_ontime_threshold,
        "consecutive_ontime_count_at_resolution": plan.consecutive_ontime_count_at_resolution,
        "created_at": plan.created_at.isoformat() if plan.created_at else "",
    }


def deadline_miss_event_to_dict(event: DeadlineMissEvent) -> dict:
    return {
        "id": event.id,
        "user_id": event.user_id,
        "deadline_type": event.deadline_type,
        "missed_at": event.missed_at.isoformat() if event.missed_at else "",
        "was_ontime_next": event.was_ontime_next,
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
