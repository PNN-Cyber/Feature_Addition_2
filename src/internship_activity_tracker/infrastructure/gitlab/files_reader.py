import base64
import logging
from typing import List, Optional
from urllib.parse import quote

from internship_activity_tracker.infrastructure.gitlab.graphql_queries import (
    GQL_PROJECT_FILE,
    GQL_PROJECT_TREE,
)

logger = logging.getLogger(__name__)


def _resolve_full_path_sync(gl, project_id: int) -> str | None:
    """Resolve project ID to fullPath via REST (GraphQL 'project' query requires fullPath, not ID)."""
    try:
        proj = gl._get(f"/projects/{project_id}")
        if proj and isinstance(proj, dict):
            return proj.get("path_with_namespace")
    except Exception:
        pass
    return None


async def read_file_content_gql(gl, project_full_path: str, file_path: str, ref: str) -> Optional[str]:
    """Read file content via GraphQL blob query."""
    gql = gl.gql
    if not gql:
        return None
    try:
        data = await gql.execute(GQL_PROJECT_FILE, {"fullPath": project_full_path, "path": file_path, "ref": ref})
        blobs = ((data.get("project") or {}).get("repository") or {}).get("blobs") or {}
        nodes = blobs.get("nodes") or []
        if nodes and nodes[0].get("rawBlob"):
            return nodes[0]["rawBlob"]
    except Exception as exc:
        logger.warning("[GraphQL/Files] read_file_content_gql failed for %s/%s: %s", project_full_path, file_path, exc)
    return None


def read_file_content(gl, project_id: int, file_path: str, ref: str) -> Optional[str]:
    """
    Read file content. Tries GraphQL first, falls back to REST.
    """
    full_path = _resolve_full_path_sync(gl, project_id)
    if full_path:
        from internship_activity_tracker.infrastructure.gitlab.bridge import run_on_loop

        try:
            content = run_on_loop(read_file_content_gql(gl, full_path, file_path, ref), timeout=30)
            if content is not None:
                return content
        except Exception:
            pass

    try:
        encoded_path = quote(file_path, safe="")
        endpoint = f"/projects/{project_id}/repository/files/{encoded_path}"
        file_obj = gl._get(endpoint, params={"ref": ref})

        if file_obj and isinstance(file_obj, dict) and "content" in file_obj:
            content_bytes = base64.b64decode(file_obj["content"])
            return content_bytes.decode("utf-8")
        return None
    except Exception:
        return None


async def list_all_files_gql(gl, project_full_path: str, ref: str = "main") -> List[str]:
    """List all files in repo via GraphQL tree query."""
    gql = gl.gql
    if not gql:
        return []
    try:
        data = await gql.execute(GQL_PROJECT_TREE, {"fullPath": project_full_path, "ref": ref})
        tree = ((data.get("project") or {}).get("repository") or {}).get("tree") or {}
        blobs = tree.get("blobs") or {}
        return [n.get("path", "") for n in (blobs.get("nodes") or []) if n.get("path")]
    except Exception as exc:
        logger.warning("[GraphQL/Files] list_all_files_gql failed for %s: %s", project_full_path, exc)
        return []


def list_all_files(gl, project_id: int, branch: str = "main") -> List[str]:
    """
    Return all file paths in repository recursively. Tries GraphQL first.
    """
    full_path = _resolve_full_path_sync(gl, project_id)
    if full_path:
        from internship_activity_tracker.infrastructure.gitlab.bridge import run_on_loop

        try:
            files = run_on_loop(list_all_files_gql(gl, full_path, ref=branch), timeout=60)
            if files:
                return files
        except Exception:
            pass

    try:
        items = gl._get_paginated(
            f"/projects/{project_id}/repository/tree",
            params={"ref": branch, "recursive": True},
            per_page=100,
            max_pages=50,
        )

        return [
            str(item.get("path", "")) for item in (items or []) if isinstance(item, dict) and item.get("type") == "blob"
        ]
    except Exception:
        return []
