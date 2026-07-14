import asyncio
import logging

import msgspec
from glabflow._retry import default_retry
from glabflow.graphql.builder import query as build_query

from internship_activity_tracker.infrastructure.gitlab._helpers import parse_gid

logger = logging.getLogger(__name__)


def _build_users_query(*, include_public_email: bool = False):
    """Build a conservative users query compatible with stricter GitLab GraphQL schemas."""
    q = (
        build_query("GetUsers")
        .arg("after", "$after", "String")
        .arg("first", "$first", "Int")
        .arg("usernames", "$usernames", "[String!]")
    )
    users_f = q.field(
        "users",
        args={
            "after": "$after",
            "first": "$first",
            "usernames": "$usernames",
        },
    )
    users_f.field("pageInfo", fields=["hasNextPage", "endCursor"])
    node_fields = ["id", "username", "name", "avatarUrl", "webUrl", "createdAt", "state"]
    if include_public_email:
        node_fields.append("publicEmail")
    users_f.field("nodes", fields=node_fields)
    return q.build()


def _gql_user_to_dict(node: dict) -> dict:
    """Normalize a GraphQL user node to the same shape as the REST /users/:id response."""
    public_email = node.get("publicEmail") or ""
    return {
        "id": parse_gid(node.get("id")),
        "username": node.get("username"),
        "name": node.get("name"),
        "avatar_url": node.get("avatarUrl"),
        "web_url": node.get("webUrl"),
        "public_email": public_email,
        "email": public_email,
        "created_at": node.get("createdAt"),
        "state": node.get("state"),
    }


class UserDict(dict):
    def __getattr__(self, name):
        try:
            return self[name]
        except KeyError:
            raise AttributeError(name)


@default_retry
async def _gl_list_users(gl, **params):
    """Typed users.list_page with glabflow retry."""
    try:
        res = await gl.get("/users", **params)
        data = msgspec.json.decode(res)
        if isinstance(data, list):
            return [UserDict(item) for item in data]
    except Exception as e:
        logger.error(f"Failed to list users: {e}")
    return []


@default_retry
async def _gl_get_user(gl, user_id: int):
    """Typed users.get with glabflow retry."""
    try:
        res = await gl.get(f"/users/{user_id}")
        data = msgspec.json.decode(res)
        if isinstance(data, dict):
            return UserDict(data)
    except Exception as e:
        logger.error(f"Failed to get user {user_id}: {e}")
    return UserDict()


async def resolve_users_bulk_async(client, usernames: list[str]) -> dict[str, dict]:
    """
    Resolve multiple GitLab usernames via glabflow-native GraphQL bulk query.
    Returns dict mapping lowercase username to user dict.
    Falls back to individual lookups if GraphQL fails.
    """
    if not usernames:
        return {}

    try:
        gql = await client._ensure_graphql_client()
        user_map: dict[str, dict] = {}
        q = _build_users_query(include_public_email=False)
        async for node in gql.stream(
            q,
            connection_path=["users"],
            variables={"usernames": usernames},
            page_size=100,
        ):
            uname = (node.get("username") or "").lower()
            if uname:
                user_map[uname] = _gql_user_to_dict(node)
        logger.info(f"[glabflow/GQL/Users/Bulk] Resolved {len(user_map)}/{len(usernames)} users")
        return user_map
    except Exception as exc:
        logger.warning(f"[glabflow/GQL/Users/Bulk] Failed, falling back to per-user lookup: {exc}")
        results = await asyncio.gather(*[get_user_by_username_async(client, u) for u in usernames])
        return {u.lower(): r for u, r in zip(usernames, results, strict=False) if r}


async def get_user_by_username_async(client, username):
    """
    Async fetch a user by username. Uses glabflow-native GraphQL query, falls back to REST.
    """
    try:
        gql = await client._ensure_graphql_client()
        q = _build_users_query(include_public_email=False)
        data = await gql.execute(str(q), {"usernames": [username], "after": None, "first": 100})
        nodes = (data.get("users") or {}).get("nodes") or []
        node = next((n for n in nodes if (n.get("username") or "").lower() == username.lower()), None)
        if node:
            logger.info(f"[glabflow/GQL/User] Resolved {username}")
            return _gql_user_to_dict(node)
    except Exception as exc:
        logger.warning(f"[glabflow/GQL/User] Fast path failed, falling back to REST: {exc}")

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


async def get_user_associations_counts_async(client, user_id: int) -> dict:
    """Fetch project/group/issue/MR totals for a user in a single REST call."""
    data = await client._async_get(f"/users/{user_id}/associations_count")
    if not isinstance(data, dict):
        data = {}
    return {
        "projects_count": data.get("projects_count", 0),
        "groups_count": data.get("groups_count", 0),
        "issues_count": data.get("issues_count", 0),
        "mr_count": data.get("merge_requests_count", 0),
    }


async def get_user_profile_combined_async(client, username: str) -> tuple[dict | None, dict, list]:
    """
    Single GraphQL query: user info + contributed projects + groups.
    Returns (user_obj, projects_dict, groups_list) with the exact same shapes
    as get_user_by_username_async / get_user_projects_async / get_user_groups_async.
    Falls back to three individual async calls if GraphQL fails.
    """
    try:
        gql = await client._ensure_graphql_client()
        q = build_query("GetUserProfileCombined").arg("username", "$username", "String!")
        user_f = q.field("user", args={"username": "$username"})
        for field in ("id", "username", "name", "avatarUrl", "webUrl", "publicEmail", "createdAt", "state"):
            user_f.field(field)
        # pyrefly: ignore [bad-argument-type]
        cp = user_f.field("contributedProjects", args={"first": 100})
        cp_nodes = cp.field("nodes")
        for field_name in ("id", "name", "nameWithNamespace", "webUrl"):
            cp_nodes.field(field_name)
        cp_nodes.field("namespace", fields=["path"])
        # pyrefly: ignore [bad-argument-type]
        pm = user_f.field("projectMemberships", args={"first": 100})
        pm_nodes = pm.field("nodes")
        pm_project = pm_nodes.field("project")
        for field_name in ("id", "name", "nameWithNamespace", "webUrl"):
            pm_project.field(field_name)
        pm_project.field("namespace", fields=["path"])
        # pyrefly: ignore [bad-argument-type]
        gr = user_f.field("groups", args={"first": 100})
        gr_nodes = gr.field("nodes")
        for field_name in ("name", "fullPath", "visibility"):
            gr_nodes.field(field_name)
        data = await gql.execute(q.build(), {"username": username})
        node = data.get("user") or {}
        if not node or (node.get("username") or "").lower() != username.lower():
            return None, {"personal": [], "contributed": [], "all": []}, []

        user_obj = _gql_user_to_dict(node)

        seen_ids: set = set()
        personal: list[dict] = []
        contributed: list[dict] = []

        def _norm_proj(p_node: dict) -> dict:
            ns = p_node.get("namespace") or {}
            return {
                "id": parse_gid(p_node.get("id")),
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
            ns_path = ((p.get("namespace") or {}).get("path") or "").lower()
            bucket = personal if ns_path == username.lower() else contributed
            bucket.append(p)

        for wrapper in (node.get("projectMemberships") or {}).get("nodes") or []:
            p_node = wrapper.get("project") or {}
            if not p_node:
                continue
            p = _norm_proj(p_node)
            if p["id"] in seen_ids:
                continue
            seen_ids.add(p["id"])
            ns_path = ((p.get("namespace") or {}).get("path") or "").lower()
            bucket = personal if ns_path == username.lower() else contributed
            bucket.append(p)

        projects_dict = {"personal": personal, "contributed": contributed, "all": personal + contributed}

        groups_list: list[dict] = []
        seen_paths: set = set()
        for g in (node.get("groups") or {}).get("nodes") or []:
            key = g.get("fullPath") or g.get("name") or ""
            if key in seen_paths:
                continue
            seen_paths.add(key)
            groups_list.append(
                {
                    "name": g.get("name"),
                    "full_path": g.get("fullPath"),
                    "visibility": g.get("visibility"),
                }
            )

        logger.info(
            "[glabflow/GQL/Combined] %s: %d projects, %d groups",
            username,
            len(personal) + len(contributed),
            len(groups_list),
        )
        return user_obj, projects_dict, groups_list

    except Exception as exc:
        logger.warning("[glabflow/GQL/Combined] Failed for %s, falling back to individual calls: %s", username, exc)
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
    Sync fetch a user by username. Uses glabflow-native GraphQL query, falls back to REST.
    """
    if client._gql:
        try:
            from internship_activity_tracker.infrastructure.gitlab.bridge import run_on_loop

            q = _build_users_query(include_public_email=False)
            data = run_on_loop(
                client._gql.execute(
                    str(q),
                    {"usernames": [username], "after": None, "first": 100},
                ),
                timeout=15,
            )
            nodes = (data.get("users") or {}).get("nodes") or []
            node = next((n for n in nodes if (n.get("username") or "").lower() == username.lower()), None)
            if node:
                logger.info(f"[glabflow/GQL/User] Resolved {username}")
                return _gql_user_to_dict(node)
        except Exception as exc:
            logger.warning(f"[glabflow/GQL/User] Fast path failed, falling back to REST: {exc}")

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
