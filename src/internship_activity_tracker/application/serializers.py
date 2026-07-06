from __future__ import annotations

from internship_activity_tracker.infrastructure.models import (
    AllotmentPreference,
    AllotmentResult,
    Batch,
    MentorBatch,
    MentorGroup,
    ProjectOpening,
    StudentCoordinator,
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


def project_opening_to_dict(opening: ProjectOpening) -> dict:
    return {
        "id": opening.id,
        "batch_id": opening.batch_id,
        "batch_name": opening.batch.name if opening.batch else "",
        "title": opening.title,
        "description": opening.description or "",
        "required_skills": opening.required_skills or [],
        "capacity": opening.capacity,
        "created_by": opening.created_by,
        "creator_name": opening.creator.name if opening.creator else "",
        "created_at": opening.created_at.isoformat() if opening.created_at else "",
    }


def allotment_preference_to_dict(pref: AllotmentPreference) -> dict:
    return {
        "id": pref.id,
        "user_id": pref.user_id,
        "user_name": pref.user.name if pref.user else "",
        "opening_id": pref.opening_id,
        "opening_title": pref.opening.title if pref.opening else "",
        "rank": pref.rank,
        "submitted_at": pref.submitted_at.isoformat() if pref.submitted_at else "",
    }


def allotment_result_to_dict(res: AllotmentResult) -> dict:
    return {
        "id": res.id,
        "user_id": res.user_id,
        "user_name": res.user.name if res.user else "",
        "opening_id": res.opening_id,
        "opening_title": res.opening.title if res.opening else "Unmatched",
        "matched_preference_rank": res.matched_preference_rank,
        "skill_fit_score": float(res.skill_fit_score) if res.skill_fit_score is not None else None,
        "finalized_by": res.finalized_by,
        "finalizer_name": res.finalizer.name if res.finalizer else "",
        "finalized_at": res.finalized_at.isoformat() if res.finalized_at else "",
    }


def student_coordinator_to_dict(sc: StudentCoordinator) -> dict:
    return {
        "id": sc.id,
        "user_id": sc.user_id,
        "user_name": sc.user.name if sc.user else "",
        "user_corpus_username": sc.user.corpus_username if sc.user else "",
        "batch_id": sc.batch_id,
        "batch_name": sc.batch.name if sc.batch else "",
        "assigned_by": sc.assigned_by,
        "assigner_name": sc.assigner.name if sc.assigner else "",
        "assigned_at": sc.assigned_at.isoformat() if sc.assigned_at else "",
        "revoked_at": sc.revoked_at.isoformat() if sc.revoked_at else "",
        "is_active": sc.revoked_at is None,
    }
