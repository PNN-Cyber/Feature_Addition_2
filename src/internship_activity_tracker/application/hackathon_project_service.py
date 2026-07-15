from __future__ import annotations

import json
from urllib.parse import quote

from sqlalchemy import select
from sqlalchemy.orm import Session

from internship_activity_tracker.application.access import require_role
from internship_activity_tracker.application.exceptions import BadRequestError, ConflictError, NotFoundError
from internship_activity_tracker.application.hackathon_service import _load_hackathon
from internship_activity_tracker.application.serializers import hackathon_project_to_dict
from internship_activity_tracker.infrastructure.gitlab.client import GitLabClient
from internship_activity_tracker.infrastructure.models import HackathonProject, HackathonSubmission, User


def link_project(
    session: Session,
    gl_client: GitLabClient,
    actor: User,
    hackathon_id: int,
    project_path: str,
    team_members: list[str],
    submission_id: int | None = None,
) -> dict:
    require_role(actor, "intern", "mentor", "admin")
    _load_hackathon(session, hackathon_id)

    if submission_id is not None:
        sub = session.scalar(
            select(HackathonSubmission).where(
                HackathonSubmission.id == submission_id,
                HackathonSubmission.hackathon_id == hackathon_id,
            )
        )
        if sub is None:
            raise NotFoundError("Submission not found.")

    project = gl_client._get(f"/projects/{quote(project_path, safe='')}")
    if not project or not isinstance(project, dict):
        raise BadRequestError(f"Project '{project_path}' not found on GitLab.")
    gitlab_project_id = project["id"]
    resolved_path = project.get("path_with_namespace", project_path)

    for username in team_members:
        resp = gl_client._get(f"/projects/{gitlab_project_id}/members/all?query={quote(username)}")
        members = resp if isinstance(resp, list) else []
        if not any(m.get("username") == username for m in members):
            raise BadRequestError(f"User '{username}' is not a member of the project.")

    existing = session.scalar(
        select(HackathonProject).where(
            HackathonProject.submission_id == submission_id,
            HackathonProject.gitlab_project_id == gitlab_project_id,
        )
    )
    if existing and submission_id is not None:
        raise ConflictError("This project is already linked to this submission.")

    proj = HackathonProject(
        hackathon_id=hackathon_id,
        submission_id=submission_id,
        gitlab_project_id=gitlab_project_id,
        project_path=resolved_path,
        team_members=json.dumps(team_members),
    )
    session.add(proj)
    session.flush()
    session.refresh(proj)
    return hackathon_project_to_dict(proj)


def list_projects(
    session: Session,
    actor: User,
    hackathon_id: int,
) -> list[dict]:
    _load_hackathon(session, hackathon_id)

    query = select(HackathonProject).where(HackathonProject.hackathon_id == hackathon_id)

    if actor.role == "intern":
        query = query.where(
            HackathonProject.submission_id.in_(
                select(HackathonSubmission.id).where(HackathonSubmission.user_id == actor.id)
            )
        )

    query = query.order_by(HackathonProject.created_at.desc())
    projects = session.scalars(query).all()
    return [hackathon_project_to_dict(p) for p in projects]


def unlink_project(
    session: Session,
    actor: User,
    hackathon_id: int,
    project_id: int,
) -> None:
    require_role(actor, "intern", "mentor", "admin")
    _load_hackathon(session, hackathon_id)

    proj = session.scalar(
        select(HackathonProject).where(
            HackathonProject.id == project_id,
            HackathonProject.hackathon_id == hackathon_id,
        )
    )
    if proj is None:
        raise NotFoundError("Project link not found.")

    if actor.role == "intern" and proj.submission_id is not None:
        sub = session.get(HackathonSubmission, proj.submission_id)
        if sub is None or sub.user_id != actor.id:
            raise NotFoundError("Project link not found.")

    session.delete(proj)
    session.flush()
