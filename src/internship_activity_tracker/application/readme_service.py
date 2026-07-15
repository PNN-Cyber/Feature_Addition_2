"""Application service for discovering and reading README files from GitLab projects."""

from __future__ import annotations

import logging
import os
import re
from typing import Any

from internship_activity_tracker.infrastructure.gitlab.files_reader import (
    list_all_files,
    read_file_content,
)

logger = logging.getLogger(__name__)

# Matches files whose basename starts with "readme" (case-insensitive).
_README_PATTERN = re.compile(r"(?:^|/)readme(?:\.[a-z0-9]+)?$", re.IGNORECASE)

_DEFAULT_GITLAB_URL = os.getenv("GITLAB_URL", "https://code.swecha.org")


def _resolve_default_branch(client, project_id: int) -> str:
    """Fetch the project's default branch via the GitLab REST API."""
    try:
        project = client._get(f"/projects/{project_id}")
        if isinstance(project, dict):
            return project.get("default_branch") or "main"
    except Exception:
        pass
    return "main"


def list_project_readmes(
    client,
    project_id: int,
    branch: str | None = None,
) -> dict[str, Any]:
    """Return all README files found in *project_id* on *branch*.

    Each entry contains ``path``, ``name`` (basename), and ``is_default``
    (``True`` for the root-level ``README.md``).  The response also carries
    ``default`` — the path of the root README, or ``None``.
    """
    resolved_branch = branch or _resolve_default_branch(client, project_id)

    try:
        all_files = list_all_files(client, project_id, branch=resolved_branch)
    except Exception as exc:
        logger.warning("Failed to list files for project %s branch %s: %s", project_id, resolved_branch, exc)
        all_files = []

    readme_paths: list[dict[str, Any]] = []
    default_path: str | None = None

    for file_path in sorted(all_files):
        if _README_PATTERN.search(file_path):
            basename = os.path.basename(file_path)
            # The root-level README.md (no directory prefix) is the default.
            is_default = "/" not in file_path and basename.lower() == "readme.md"
            readme_paths.append(
                {
                    "path": file_path,
                    "name": basename,
                    "is_default": is_default,
                }
            )
            if is_default:
                default_path = file_path

    return {
        "project_id": project_id,
        "branch": resolved_branch,
        "readmes": readme_paths,
        "default": default_path,
    }


def get_project_readme_content(
    client,
    project_id: int,
    file_path: str,
    branch: str | None = None,
) -> dict[str, Any]:
    """Read the content of a specific README file from a GitLab project.

    Returns a dict with ``project_id``, ``branch``, ``path``, and ``content``.
    Raises ``FileNotFoundError`` when the file cannot be read.
    """
    resolved_branch = branch or _resolve_default_branch(client, project_id)

    content = read_file_content(client, project_id, file_path, ref=resolved_branch)

    if content is None:
        raise FileNotFoundError(
            f"README file '{file_path}' not found in project {project_id} on branch '{resolved_branch}'."
        )

    return {
        "project_id": project_id,
        "branch": resolved_branch,
        "path": file_path,
        "content": content,
    }
