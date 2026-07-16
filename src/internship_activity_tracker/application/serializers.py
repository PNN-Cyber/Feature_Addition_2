from __future__ import annotations

from datetime import datetime, timezone

from geoalchemy2 import WKBElement
from shapely import wkb

from internship_activity_tracker.infrastructure.models import (
    Batch,
    Hackathon,
    HackathonLocation,
    HackathonPhase,
    HackathonProject,
    HackathonRegistration,
    HackathonSubmission,
    MentorBatch,
    MentorGroup,
    Project,
    SupervisorEvaluation,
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


def project_to_dict(project: Project) -> dict:
    return {
        "id": project.id,
        "batch_id": project.batch_id,
        "gitlab_project_id": project.gitlab_project_id,
        "path": project.path,
        "deployment_url": project.deployment_url,
        "created_at": project.created_at,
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
        "score": score,
        "evaluated_at": evaluation.evaluated_at.isoformat() if evaluation.evaluated_at else "",
    }


def _remaining_time(deadline: datetime) -> str | None:
    now = datetime.now(timezone.utc)
    if deadline <= now:
        return "overdue"
    delta = deadline - now
    days = delta.days
    hours = delta.seconds // 3600
    if days > 0:
        return f"{days}d {hours}h remaining"
    return f"{hours}h remaining"


def hackathon_phase_to_dict(
    phase: HackathonPhase, *, user_submissions: dict[int, HackathonSubmission] | None = None
) -> dict:
    result = {
        "id": phase.id,
        "hackathon_id": phase.hackathon_id,
        "name": phase.name,
        "description": phase.description,
        "order": phase.order,
        "submission_deadline": phase.submission_deadline,
        "max_score": phase.max_score,
    }
    return result


def hackathon_phase_to_dict_detailed(
    phase: HackathonPhase,
    user_id: int,
    user_submissions: dict[int, HackathonSubmission],
) -> dict:
    sub = user_submissions.get(phase.id)
    submission_status = "none"
    if sub is not None:
        submission_status = "scored" if sub.score is not None else "submitted"

    return {
        "id": phase.id,
        "hackathon_id": phase.hackathon_id,
        "name": phase.name,
        "description": phase.description,
        "order": phase.order,
        "submission_deadline": phase.submission_deadline,
        "max_score": phase.max_score,
        "remaining_time": _remaining_time(phase.submission_deadline),
        "submission_status": submission_status,
    }


def hackathon_to_dict(hackathon: Hackathon) -> dict:
    return {
        "id": hackathon.id,
        "name": hackathon.name,
        "description": hackathon.description,
        "batch_id": hackathon.batch_id,
        "start_date": hackathon.start_date,
        "end_date": hackathon.end_date,
        "max_team_size": hackathon.max_team_size,
        "status": hackathon.status,
        "created_by": hackathon.created_by,
        "created_at": hackathon.created_at,
        "updated_at": hackathon.updated_at,
        "phases": [hackathon_phase_to_dict(p) for p in hackathon.phases],
        "participant_count": len(hackathon.registrations),
    }


def hackathon_detail_to_dict(
    hackathon: Hackathon,
    user_id: int,
    user_submissions: dict[int, HackathonSubmission],
) -> dict:
    return {
        "id": hackathon.id,
        "name": hackathon.name,
        "description": hackathon.description,
        "batch_id": hackathon.batch_id,
        "start_date": hackathon.start_date,
        "end_date": hackathon.end_date,
        "max_team_size": hackathon.max_team_size,
        "status": hackathon.status,
        "created_by": hackathon.created_by,
        "created_at": hackathon.created_at,
        "updated_at": hackathon.updated_at,
        "phases": [hackathon_phase_to_dict_detailed(p, user_id, user_submissions) for p in hackathon.phases],
        "participant_count": len(hackathon.registrations),
        "is_registered": any(r.user_id == user_id for r in hackathon.registrations),
    }


def hackathon_list_to_dict(hackathon: Hackathon, user_id: int) -> dict:
    return {
        "id": hackathon.id,
        "name": hackathon.name,
        "description": hackathon.description,
        "batch_id": hackathon.batch_id,
        "start_date": hackathon.start_date,
        "end_date": hackathon.end_date,
        "status": hackathon.status,
        "phase_count": len(hackathon.phases),
        "participant_count": len(hackathon.registrations),
        "is_registered": any(r.user_id == user_id for r in hackathon.registrations),
    }


def registration_to_dict(reg: HackathonRegistration) -> dict:
    return {
        "id": reg.id,
        "hackathon_id": reg.hackathon_id,
        "user_id": reg.user_id,
        "team_id": reg.team_id,
        "registered_at": reg.registered_at,
    }


def submission_to_dict(sub: HackathonSubmission) -> dict:
    return {
        "id": sub.id,
        "hackathon_id": sub.hackathon_id,
        "phase_id": sub.phase_id,
        "user_id": sub.user_id,
        "team_id": sub.team_id,
        "submitted_at": sub.submitted_at,
        "file_urls": [f.file_url for f in (sub.files or [])],
        "notes": sub.notes,
        "score": sub.score,
        "evaluator_id": sub.evaluator_id,
        "evaluated_at": sub.evaluated_at,
    }


def leaderboard_entry_to_dict(rank: int, user: User, total_score: float, submissions_count: int) -> dict:
    return {
        "rank": rank,
        "user_id": user.id,
        "user_name": user.name,
        "username": user.corpus_username,
        "total_score": total_score,
        "submissions_count": submissions_count,
    }


def _parse_coordinates(coord) -> tuple[float, float] | tuple[None, None]:
    if coord is None:
        return None, None
    if isinstance(coord, WKBElement):
        shape = wkb.loads(bytes(coord.data))
        return float(shape.x), float(shape.y)  # lng, lat
    return None, None


def hackathon_project_to_dict(proj: HackathonProject) -> dict:
    import json

    members = []
    if proj.team_members:
        try:
            members = json.loads(proj.team_members)
        except (json.JSONDecodeError, TypeError):
            members = []
    return {
        "id": proj.id,
        "hackathon_id": proj.hackathon_id,
        "submission_id": proj.submission_id,
        "gitlab_project_id": proj.gitlab_project_id,
        "project_path": proj.project_path,
        "team_members": members,
        "created_at": proj.created_at,
    }


def location_to_dict(loc: HackathonLocation) -> dict:
    lng, lat = _parse_coordinates(loc.coordinates)
    return {
        "id": loc.id,
        "hackathon_id": loc.hackathon_id,
        "venue_name": loc.venue_name,
        "address": loc.address,
        "longitude": lng,
        "latitude": lat,
    }
