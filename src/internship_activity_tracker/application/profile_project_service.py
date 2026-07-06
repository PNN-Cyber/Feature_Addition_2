from __future__ import annotations

import urllib.parse

from sqlalchemy.orm import Session

from internship_activity_tracker.application.exceptions import ConflictError, ForbiddenError, NotFoundError
from internship_activity_tracker.application.serializers import profile_project_to_dict
from internship_activity_tracker.application.user_service import _get_user
from internship_activity_tracker.infrastructure.gitlab.client import GitLabClient
from internship_activity_tracker.infrastructure.models import User
from internship_activity_tracker.infrastructure.repositories import profile_project as repo


def _resolve_gitlab_project(gl_client: GitLabClient | None, gitlab_project_path: str, data: dict) -> None:
    if not gitlab_project_path or not gitlab_project_path.strip():
        return

    if not gl_client:
        raise ForbiddenError("GitLab connection is required to resolve gitlab_project_path.")

    try:
        project_path_encoded = urllib.parse.quote(gitlab_project_path.strip(), safe="")
        gl_project = gl_client._get(f"/projects/{project_path_encoded}")
        if not gl_project or "id" not in gl_project:
            raise NotFoundError(f"GitLab project path '{gitlab_project_path}' not found on GitLab.")

        # Overwrite repo_url with the web_url from GitLab
        data["repo_url"] = gl_project.get("web_url")

        # Populate title if empty
        if not data.get("title") or not data["title"].strip():
            data["title"] = gl_project.get("name")

        # Populate description if empty
        if not data.get("description") or not data["description"].strip():
            data["description"] = gl_project.get("description")
    except Exception as exc:
        if isinstance(exc, (ForbiddenError, NotFoundError)):
            raise exc
        raise ConflictError(f"Failed to fetch GitLab project metadata: {exc}")


def create_project(session: Session, actor: User, data: dict, gl_client: GitLabClient | None = None) -> dict:
    if actor.role != "intern":
        raise ForbiddenError("Only interns can create profile projects.")

    _resolve_gitlab_project(gl_client, data.get("gitlab_project_path", ""), data)

    project = repo.create_project(session, actor.id, data)
    return profile_project_to_dict(project)


def update_project(
    session: Session, actor: User, project_id: int, data: dict, gl_client: GitLabClient | None = None
) -> dict:
    project = repo.get_project(session, project_id)
    if not project:
        raise NotFoundError("Project not found.")

    if project.user_id != actor.id:
        raise ForbiddenError("You do not have permission to modify this project.")

    # If gitlab_project_path is provided in updates and differs or is newly set, re-resolve
    new_path = data.get("gitlab_project_path")
    if new_path is not None and new_path != project.gitlab_project_path:
        # Prepare a temp dict to fetch metadata, merging current values so we don't overwrite manual changes
        temp_data = {
            "title": data.get("title") or project.title,
            "description": data.get("description") or project.description or "",
            "repo_url": data.get("repo_url") or project.repo_url or "",
        }
        _resolve_gitlab_project(gl_client, new_path, temp_data)
        data["repo_url"] = temp_data["repo_url"]
        if temp_data.get("title") != project.title:
            data["title"] = temp_data["title"]
        if temp_data.get("description") != project.description:
            data["description"] = temp_data["description"]

    updated_project = repo.update_project(session, project, data)
    return profile_project_to_dict(updated_project)


def delete_project(session: Session, actor: User, project_id: int) -> None:
    project = repo.get_project(session, project_id)
    if not project:
        raise NotFoundError("Project not found.")

    if project.user_id != actor.id:
        raise ForbiddenError("You do not have permission to modify this project.")

    repo.delete_project(session, project)


def list_projects(session: Session, actor: User, user_id: int | None = None) -> list[dict]:
    if user_id is not None:
        target_user = _get_user(session, user_id)
        if actor.role == "intern" and target_user.id != actor.id:
            raise ForbiddenError("Interns can only view their own profile projects.")
        elif actor.role == "mentor":
            allowed = {assignment.batch_id for assignment in actor.mentor_batches}
            if target_user.batch_id not in allowed:
                raise ForbiddenError("You do not have access to this user.")
        projects = repo.list_projects_by_user_id(session, target_user.id)
    else:
        projects = repo.list_projects_by_user_id(session, actor.id)

    return [profile_project_to_dict(p) for p in projects]
