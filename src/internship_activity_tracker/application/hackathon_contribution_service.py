from __future__ import annotations

import json

from sqlalchemy import select
from sqlalchemy.orm import Session

from internship_activity_tracker.application.exceptions import NotFoundError
from internship_activity_tracker.application.hackathon_service import _load_hackathon
from internship_activity_tracker.infrastructure.gitlab.client import GitLabClient
from internship_activity_tracker.infrastructure.models import HackathonProject, User

WEIGHTS = {"commits": 0.4, "mrs": 0.3, "issues": 0.3}


def get_contributions(
    session: Session,
    gl_client: GitLabClient,
    actor: User,
    hackathon_id: int,
    project_link_id: int,
) -> dict:
    hackathon = _load_hackathon(session, hackathon_id)
    project_link = session.scalar(
        select(HackathonProject).where(
            HackathonProject.id == project_link_id,
            HackathonProject.hackathon_id == hackathon_id,
        )
    )
    if project_link is None:
        raise NotFoundError("Project link not found.")

    start = hackathon.start_date.isoformat()
    end = hackathon.end_date.isoformat()
    pid = project_link.gitlab_project_id
    project_path = project_link.project_path
    members = _load_team_members(project_link)

    entries = []
    for username in members:
        commits = _count_commits(gl_client, pid, username, start, end)
        mrs = _count_mrs(gl_client, pid, username, start, end)
        issues = _count_issues(gl_client, pid, username, start, end)
        raw_score = commits * WEIGHTS["commits"] + mrs * WEIGHTS["mrs"] + issues * WEIGHTS["issues"]
        entries.append(
            {
                "username": username,
                "commits": commits,
                "mrs": mrs,
                "issues": issues,
                "raw_score": round(raw_score, 2),
                "percentage": 0.0,
            }
        )

    # pyrefly: ignore [unsupported-operation]
    total = sum(float(e["raw_score"]) for e in entries)
    if total > 0:
        for e in entries:
            # pyrefly: ignore [unsupported-operation]
            e["percentage"] = round((float(e["raw_score"]) / total) * 100, 2)

    return {
        "hackathon_id": hackathon_id,
        "project_id": project_link_id,
        "project_path": project_path,
        "start_date": hackathon.start_date,
        "end_date": hackathon.end_date,
        "members": entries,
    }


def _load_team_members(project_link: HackathonProject) -> list[str]:
    if not project_link.team_members:
        return []
    try:
        return json.loads(project_link.team_members)
    except (json.JSONDecodeError, TypeError):
        return []


def _count_commits(gl_client: GitLabClient, project_id: int, username: str, since: str, until: str) -> int:
    page = 1
    total = 0
    while True:
        try:
            data = gl_client._get(
                f"/projects/{project_id}/repository/commits",
                params={"since": since, "until": until, "author": username, "per_page": 100, "page": page},
            )
        except Exception:
            break
        if not isinstance(data, list) or not data:
            break
        total += len(data)
        if len(data) < 100:
            break
        page += 1
    return total


def _count_mrs(gl_client: GitLabClient, project_id: int, username: str, since: str, until: str) -> int:
    page = 1
    total = 0
    while True:
        try:
            data = gl_client._get(
                f"/projects/{project_id}/merge_requests",
                params={
                    "author_username": username,
                    "created_after": since,
                    "created_before": until,
                    "state": "all",
                    "per_page": 100,
                    "page": page,
                },
            )
        except Exception:
            break
        if not isinstance(data, list) or not data:
            break
        total += len(data)
        if len(data) < 100:
            break
        page += 1
    return total


def _count_issues(gl_client: GitLabClient, project_id: int, username: str, since: str, until: str) -> int:
    page = 1
    total = 0
    while True:
        try:
            data = gl_client._get(
                f"/projects/{project_id}/issues",
                params={
                    "author_username": username,
                    "created_after": since,
                    "created_before": until,
                    "state": "all",
                    "per_page": 100,
                    "page": page,
                },
            )
        except Exception:
            break
        if not isinstance(data, list) or not data:
            break
        total += len(data)
        if len(data) < 100:
            break
        page += 1
    return total
