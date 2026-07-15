from __future__ import annotations

from urllib.parse import quote

import requests
from sqlalchemy import select
from sqlalchemy.orm import Session

from internship_activity_tracker.application.access import can_access_batch, require_role
from internship_activity_tracker.application.exceptions import BadRequestError, ConflictError, NotFoundError
from internship_activity_tracker.application.serializers import project_to_dict
from internship_activity_tracker.infrastructure.gitlab.projects import get_user_projects
from internship_activity_tracker.infrastructure.models import Project, User


def _validate_url_reachable(url: str) -> None:
    try:
        resp = requests.head(url, allow_redirects=True, timeout=10)
        if resp.status_code >= 400:
            raise BadRequestError(f"Deployment URL is not reachable (HTTP {resp.status_code}).")
    except requests.RequestException as exc:
        raise BadRequestError(f"Deployment URL is not reachable: {exc}") from exc


def _resolve_gitlab_project(client, path: str) -> tuple[int, str]:
    """Resolve a GitLab project path to (gitlab_project_id, canonical_path)."""
    try:
        encoded = quote(path.replace(" ", "%20"), safe="")
        proj = client._get(f"/projects/{encoded}")
        if not proj or not isinstance(proj, dict) or "id" not in proj:
            raise BadRequestError(f"GitLab project '{path}' not found.")
        return proj["id"], proj.get("path_with_namespace", path)
    except BadRequestError:
        raise
    except Exception as exc:
        raise BadRequestError(f"Failed to resolve GitLab project '{path}': {exc}") from exc


def create_project(session: Session, user: User, client, batch_id: int, path: str, deployment_url: str) -> dict:
    require_role(user, "admin", "mentor")
    if user.role == "mentor" and not can_access_batch(session, user, batch_id):
        raise ConflictError("You do not have access to this batch.")

    _validate_url_reachable(deployment_url)
    gitlab_project_id, canonical_path = _resolve_gitlab_project(client, path)

    existing = session.scalar(
        select(Project).where(
            Project.batch_id == batch_id,
            Project.gitlab_project_id == gitlab_project_id,
        )
    )
    if existing:
        raise ConflictError("This project is already linked to the batch.")

    project = Project(
        batch_id=batch_id, gitlab_project_id=gitlab_project_id, path=canonical_path, deployment_url=deployment_url
    )
    session.add(project)
    session.flush()
    return project_to_dict(project)


def list_projects(session: Session, user: User, batch_id: int | None = None) -> list[dict]:
    query = select(Project).order_by(Project.id)
    if batch_id is not None:
        query = query.where(Project.batch_id == batch_id)
    projects = session.scalars(query).all()
    return [project_to_dict(p) for p in projects]


def get_project(session: Session, user: User, project_id: int) -> dict:
    project = session.get(Project, project_id)
    if project is None:
        raise NotFoundError("Project not found.")
    return project_to_dict(project)


def get_available_projects(client, gitlab_user_id: int, gitlab_username: str) -> dict:
    projects = get_user_projects(client, gitlab_user_id, gitlab_username)

    def _to_record(p: dict) -> dict:
        ns = p.get("namespace", {})
        kind = "personal" if ns.get("kind") == "user" else "contributed"
        return {
            "gitlab_project_id": p["id"],
            "name": p["name"],
            "name_with_namespace": p["name_with_namespace"],
            "web_url": p["web_url"],
            "kind": kind,
        }

    return {
        "personal": [_to_record(p) for p in projects.get("personal", [])],
        "contributed": [_to_record(p) for p in projects.get("contributed", [])],
    }


def delete_project(session: Session, user: User, project_id: int) -> None:
    require_role(user, "admin", "mentor")
    project = session.get(Project, project_id)
    if project is None:
        raise NotFoundError("Project not found.")
    if user.role == "mentor" and not can_access_batch(session, user, project.batch_id):
        raise ConflictError("You do not have access to this batch.")
    session.delete(project)
    session.flush()
