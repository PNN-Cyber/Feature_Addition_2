import logging
import os
from typing import Any, Dict, List, Union, cast
from urllib.parse import urlparse

import glabflow
import msgspec

from internship_activity_tracker.infrastructure.gitlab.graphql_queries import GQL_PROJECT_BRANCHES

from .bridge import run_on_loop as _run_sync

logger = logging.getLogger(__name__)
_JSON_DECODER = msgspec.json.Decoder()


def extract_path_from_url(input_str: Any) -> str:
    try:
        path = urlparse(str(input_str)).path.strip("/")
        return path[:-4] if path.endswith(".git") else path
    except Exception:
        return str(input_str).strip()


def _decode(raw: Any) -> Union[Dict[Any, Any], List[Any]]:
    if isinstance(raw, (dict, list)):
        return raw
    if isinstance(raw, (bytes, bytearray)):
        try:
            val = _JSON_DECODER.decode(raw)
            if isinstance(val, (dict, list)):
                return val
            return {}
        except Exception:
            return {}
    return {}


def get_project_branches_gql(client, project_full_path: str) -> List[str]:
    """Fetch branch names via GraphQL."""
    try:
        from internship_activity_tracker.infrastructure.gitlab.bridge import run_on_loop

        async def _fetch():
            gql = await client._ensure_graphql_client()
            data = await gql.execute(GQL_PROJECT_BRANCHES, {"fullPath": project_full_path})
            repo = (data.get("project") or {}).get("repository") or {}
            return repo.get("branchNames") or []

        return sorted(run_on_loop(_fetch(), timeout=30))
    except Exception as exc:
        logger.warning("[GraphQL/Branches] Failed for %s: %s", project_full_path, exc)
        return []


def _resolve_full_path(client, project_id: Union[int, str]) -> str | None:
    """Resolve project ID to fullPath via REST (GraphQL 'project' field requires fullPath, not ID)."""
    try:
        proj = client._get(f"/projects/{project_id}")
        if proj and isinstance(proj, dict):
            return proj.get("path_with_namespace")
    except Exception:
        pass
    return None


def get_project_branches(client, project_id: Union[int, str]) -> List[str]:
    """
    Fetch all branch names for a project. Tries GraphQL first, falls back to REST.
    `client` is the GitLabClient wrapper (infrastructure/gitlab/client.py).
    """
    full_path = _resolve_full_path(client, project_id)
    if full_path:
        branches = get_project_branches_gql(client, full_path)
        if branches:
            return branches
    try:
        branches = client._get_paginated(
            f"/projects/{str(project_id).replace('/', '%2F')}/repository/branches",
            per_page=100,
            max_pages=10,
        )
        return sorted(b.get("name", "") for b in (branches or []) if b.get("name"))
    except Exception:
        return []


def get_user_from_token(base_url: str, token: str) -> Union[Dict[str, Any], str]:
    async def _fetch():
        api_base = base_url.rstrip("/") + "/api/v4"
        async with glabflow.Client(
            base_url=api_base,
            token=token,
            timeout=15,
            ssl=os.environ.get("GITLAB_SSL_VERIFY", "True").lower() in ("true", "1", "t"),
        ) as gl:
            raw = await gl.get("/user")
            user = _decode(raw)
            if user and isinstance(user, dict):
                return user
            return "Error validating token: User is None"

    try:
        # Cast the result of _run_sync to satisfy Mypy
        return cast(Union[Dict[str, Any], str], _run_sync(_fetch()))
    except Exception as e:
        return f"Error validating token: {e}"


def get_user_groups_by_token(base_url: str, token: str) -> List[Dict[str, Any]]:
    async def _fetch():
        api_base = base_url.rstrip("/") + "/api/v4"
        result = []
        async with glabflow.Client(
            base_url=api_base,
            token=token,
            timeout=15,
            ssl=os.environ.get("GITLAB_SSL_VERIFY", "True").lower() in ("true", "1", "t"),
        ) as gl:
            async for raw_page in gl.paginate("/groups", membership="true", per_page=100):
                page = _decode(raw_page)
                if isinstance(page, list):
                    result.extend(page)
        return result

    try:
        return cast(List[Dict[str, Any]], _run_sync(_fetch()))
    except Exception as e:
        return f"Error fetching groups: {e}"  # type: ignore
