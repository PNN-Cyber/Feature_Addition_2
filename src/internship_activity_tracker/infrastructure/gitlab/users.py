import asyncio
import logging

import msgspec
from glabflow._retry import default_retry

from internship_activity_tracker.infrastructure.gitlab.graphql_client import _parse_gid
from internship_activity_tracker.infrastructure.gitlab.graphql_queries import (
    GQL_USER_LOOKUP,
    GQL_USER_PROFILE_COMBINED,
    GQL_USERS_BULK,
)

logger = logging.getLogger(__name__)


def _gql_user_to_dict(node: dict) -> dict:
    """Normalize a GraphQL user node to the same shape as the REST /users/:id response."""
    public_email = node.get("publicEmail") or ""
    return {
        "id": _parse_gid(node.get("id")),
        "username": node.get("username"),
        "name": node.get("name"),
        "avatar_url": node.get("avatarUrl"),
        "web_url": node.get("webUrl"),
        "public_email": public_email,
        "email": public_email,
        "created_at": node.get("createdAt"),
        "state": node.get("state"),
    }


@default_retry
async def _gl_list_users(gl, **params):
    """Typed users.list_page with glabflow retry."""
    return await gl.users.list_page(**params)


@default_retry
async def _gl_get_user(gl, user_id: int):
    """Typed users.get with glabflow retry."""
    return await gl.users.get(user_id)


async def resolve_users_bulk_async(client, usernames: list[str]) -> dict[str, dict]:
    """
    Resolve multiple GitLab usernames in a single GraphQL query.
    Returns dict mapping lowercase username → user dict.
    Falls back to individual lookups if GraphQL fails.
    """
    if not usernames:
        return {}

    try:
        gql = await client._ensure_graphql_client()
        user_map: dict[str, dict] = {}
        after = None
        while True:
            data = await gql.query(GQL_USERS_BULK, {"usernames": usernames, "after": after})
            conn = data.get("users") or {}
            for node in conn.get("nodes") or []:
                uname = (node.get("username") or "").lower()
                if uname:
                    user_map[uname] = _gql_user_to_dict(node)
            pi = conn.get("pageInfo") or {}
            if not pi.get("hasNextPage"):
                break
            after = pi["endCursor"]
        logger.info(f"[GraphQL/Users/Bulk] Resolved {len(user_map)}/{len(usernames)} users")
        return user_map
    except Exception as exc:
        logger.warning(f"[GraphQL/Users/Bulk] Failed, falling back to per-user lookup: {exc}")
        import asyncio
        results = await asyncio.gather(*[get_user_by_username_async(client, u) for u in usernames])
        return {u.lower(): r for u, r in zip(usernames, results) if r}


async def get_user_by_username_async(client, username):
    """
    Async fetch a user by username. Tries GraphQL first, falls back to REST.
    """
    try:
        gql = await client._ensure_graphql_client()
        data = await gql.query(GQL_USER_LOOKUP, {"username": username})
        node = data.get("user") or {}
        if node and node.get("username", "").lower() == username.lower():
            logger.info(f"[GraphQL/User] Resolved {username}")
            return _gql_user_to_dict(node)
    except Exception as exc:
        logger.warning(f"[GraphQL/User] Fast path failed, falling back to REST: {exc}")

    # REST fallback via typed API
    gl = await client._ensure_rest_client()
    users = await _gl_list_users(gl, username=username)
    if not users:
        users = await _gl_list_users(gl, search=username)

    if users:
        target = next((u for u in users if u.username.lower() == username.lower()), None)
        if not target:
            return None
        try:
            full = await _gl_get_user(gl, target.id)
            if full and full.id:
                return msgspec.to_builtins(full)
        except Exception:
            pass
        return msgspec.to_builtins(target)

    return None


async def get_user_profile_combined_async(
    client, username: str
) -> tuple[dict | None, dict, list]:
    """
    Single GraphQL query: user info + contributed projects + groups.
    Returns (user_obj, projects_dict, groups_list) with the exact same shapes
    as get_user_by_username_async / get_user_projects_async / get_user_groups_async.
    Falls back to three individual async calls if GraphQL fails.
    """
    try:
        gql = await client._ensure_graphql_client()
        data = await gql.query(GQL_USER_PROFILE_COMBINED, {"username": username})
        node = data.get("user") or {}
        if not node or (node.get("username") or "").lower() != username.lower():
            return None, {"personal": [], "contributed": [], "all": []}, []

        user_obj = _gql_user_to_dict(node)

        # --- projects (same normalisation as get_user_projects_graphql) ---
        seen_ids: set = set()
        personal: list[dict] = []
        contributed: list[dict] = []

        def _norm_proj(p_node: dict) -> dict:
            ns = p_node.get("namespace") or {}
            return {
                "id": _parse_gid(p_node.get("id")),
                "name": p_node.get("name"),
                "name_with_namespace": p_node.get("nameWithNamespace"),
                "web_url": p_node.get("webUrl"),
                "namespace": {
                    "path": ns.get("path"),
                    "kind": "user" if (ns.get("path") or "").lower() == username.lower() else "group",
                },
            }

        for p_node in (node.get("contributedProjects") or {}).get("nodes") or []:
            p = _norm_proj(p_node)
            if p["id"] in seen_ids:
                continue
            seen_ids.add(p["id"])
            bucket = personal if (p.get("namespace") or {}).get("path", "").lower() == username.lower() else contributed
            bucket.append(p)

        for wrapper in (node.get("projectMemberships") or {}).get("nodes") or []:
            p_node = wrapper.get("project") or {}
            if not p_node:
                continue
            p = _norm_proj(p_node)
            if p["id"] in seen_ids:
                continue
            seen_ids.add(p["id"])
            bucket = personal if (p.get("namespace") or {}).get("path", "").lower() == username.lower() else contributed
            bucket.append(p)

        projects_dict = {"personal": personal, "contributed": contributed, "all": personal + contributed}

        # --- groups (same normalisation as get_user_groups_graphql) ---
        groups_list: list[dict] = []
        seen_paths: set = set()
        for g in (node.get("groups") or {}).get("nodes") or []:
            key = g.get("fullPath") or g.get("name") or ""
            if key in seen_paths:
                continue
            seen_paths.add(key)
            groups_list.append({
                "name": g.get("name"),
                "full_path": g.get("fullPath"),
                "visibility": g.get("visibility"),
            })

        logger.info(
            "[GraphQL/Combined] %s: %d projects, %d groups",
            username, len(personal) + len(contributed), len(groups_list),
        )
        return user_obj, projects_dict, groups_list

    except Exception as exc:
        logger.warning("[GraphQL/Combined] Failed for %s, falling back to individual calls: %s", username, exc)
        # Lazy imports to avoid circular dependency (groups imports from users)
        from internship_activity_tracker.infrastructure.gitlab import groups as _groups
        from internship_activity_tracker.infrastructure.gitlab import projects as _projects

        user_obj = await get_user_by_username_async(client, username)
        if not user_obj:
            return None, {"personal": [], "contributed": [], "all": []}, []
        user_id = user_obj.get("id")
        projects_dict, groups_list = await asyncio.gather(
            _projects.get_user_projects_async(client, user_id, username),
            _groups.get_user_groups_async(client, user_id, username=username),
        )
        return user_obj, projects_dict, groups_list


def get_user_by_username(client, username):
    """
    Sync fetch a user by username. Tries GraphQL first, falls back to REST.
    """
    if client._gql:
        try:
            from internship_activity_tracker.infrastructure.gitlab.bridge import run_on_loop

            data = run_on_loop(client._gql.query(GQL_USER_LOOKUP, {"username": username}), timeout=15)
            node = data.get("user") or {}
            if node and node.get("username", "").lower() == username.lower():
                logger.info(f"[GraphQL/User] Resolved {username}")
                return _gql_user_to_dict(node)
        except Exception as exc:
            logger.warning(f"[GraphQL/User] Fast path failed, falling back to REST: {exc}")

    # REST fallback (sync path — glabflow typed API is async-only)
    users_data = client._get("/users", params={"username": username})
    if not users_data or not isinstance(users_data, list) or len(users_data) == 0:
        users_data = client._get("/users", params={"search": username})

    if users_data and isinstance(users_data, list):
        target_user = next((u for u in users_data if str(u.get("username", "")).lower() == username.lower()), None)
        if not target_user:
            return None
        user_id = target_user.get("id")
        if user_id:
            full_user = client._get(f"/users/{user_id}")
            if full_user and isinstance(full_user, dict) and full_user.get("id"):
                return full_user
        return target_user

    return None
