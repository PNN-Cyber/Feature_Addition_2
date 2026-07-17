from __future__ import annotations

import concurrent.futures as cf
from urllib.parse import quote

import requests
from sqlalchemy import select
from sqlalchemy.orm import Session

from internship_activity_tracker.application.access import can_access_batch, require_role
from internship_activity_tracker.application.exceptions import BadRequestError, ConflictError, NotFoundError
from internship_activity_tracker.application.serializers import project_to_dict
from internship_activity_tracker.infrastructure.gitlab.issues import get_user_issues
from internship_activity_tracker.infrastructure.gitlab.merge_requests import get_user_mrs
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


def create_project(
    session: Session, user: User, client, batch_id: int, path: str, deployment_url: str | None = None
) -> dict:
    require_role(user, "admin", "mentor")
    if user.role == "mentor" and not can_access_batch(session, user, batch_id):
        raise ConflictError("You do not have access to this batch.")

    if deployment_url:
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


def _count_user_commits(
    client, gitlab_username: str, gitlab_project_id: int, since: str | None, until: str | None
) -> int:
    params: dict = {"per_page": 100}
    if since:
        params["since"] = since
    if until:
        params["until"] = until
    try:
        commits = client._get_paginated(
            f"/projects/{gitlab_project_id}/repository/commits",
            params=params,
            max_pages=5,
        )
        return len(commits) if commits else 0
    except Exception:
        return 0


def _latest_pipeline_status(client, gitlab_project_id: int) -> str | None:
    try:
        pipelines = client._get(
            f"/projects/{gitlab_project_id}/pipelines",
            params={"per_page": 1, "order_by": "id", "sort": "desc"},
        )
        if pipelines and isinstance(pipelines, list) and len(pipelines) > 0:
            return pipelines[0].get("status")
    except Exception:
        pass
    return None


def get_project_analytics(
    session: Session,
    user: User,
    client,
    project_id: int,
    since: str | None = None,
    until: str | None = None,
) -> dict:
    project = session.get(Project, project_id)
    if project is None:
        raise NotFoundError("Project not found.")

    batch_users = session.scalars(
        select(User).where(User.batch_id == project.batch_id, User.gitlab_username.isnot(None))
    ).all()

    gitlab_project_id = project.gitlab_project_id
    pid_list = [gitlab_project_id]

    total_commits = 0
    total_issues_authored = 0
    total_issues_assigned = 0
    total_mrs_authored = 0
    total_mrs_merged = 0

    def _process_user(bu: User) -> tuple[int, int, int, int, int]:
        gu = bu.gitlab_username
        if not gu:
            return (0, 0, 0, 0, 0)
        c = _count_user_commits(client, gu, gitlab_project_id, since, until)
        try:
            _, mr_stats = get_user_mrs(client, bu.id, gu, since, until, pid_list)
        except Exception:
            mr_stats = {}
        try:
            _, issue_stats = get_user_issues(client, bu.id, gu, since, until, pid_list)
        except Exception:
            issue_stats = {}
        return (
            c,
            issue_stats.get("total", 0),
            issue_stats.get("assigned", 0),
            mr_stats.get("total", 0),
            mr_stats.get("merged", 0),
        )

    with cf.ThreadPoolExecutor(max_workers=8) as pool:
        futures = [pool.submit(_process_user, bu) for bu in batch_users]
        for future in cf.as_completed(futures):
            try:
                c, ia, ias, ma, mm = future.result()
                total_commits += c
                total_issues_authored += ia
                total_issues_assigned += ias
                total_mrs_authored += ma
                total_mrs_merged += mm
            except Exception:
                pass

    pipeline_status = _latest_pipeline_status(client, gitlab_project_id)

    return {
        "project_id": project.id,
        "gitlab_project_id": gitlab_project_id,
        "path": project.path,
        "since": since,
        "until": until,
        "commits": total_commits,
        "issues_authored": total_issues_authored,
        "issues_assigned": total_issues_assigned,
        "mrs_authored": total_mrs_authored,
        "mrs_merged": total_mrs_merged,
        "latest_pipeline_status": pipeline_status,
    }


def update_project(session: Session, user: User, project_id: int, *, deployment_url: str | None = None) -> dict:
    project = session.get(Project, project_id)
    if project is None:
        raise NotFoundError("Project not found.")
    if deployment_url is not None:
        _validate_url_reachable(deployment_url)
        project.deployment_url = deployment_url
    session.flush()
    return project_to_dict(project)


def delete_project(session: Session, user: User, project_id: int) -> None:
    require_role(user, "admin", "mentor")
    project = session.get(Project, project_id)
    if project is None:
        raise NotFoundError("Project not found.")
    if user.role == "mentor" and not can_access_batch(session, user, project.batch_id):
        raise ConflictError("You do not have access to this batch.")
    session.delete(project)
    session.flush()
