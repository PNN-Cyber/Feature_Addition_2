import logging
from dataclasses import dataclass
from typing import Any

from glabflow import fanout

from internship_activity_tracker.infrastructure.gitlab.graphql_queries import GQL_USER_GROUPS
from internship_activity_tracker.infrastructure.gitlab.users import _gl_get_user, _gl_list_users


@dataclass
class RepoDiscoveryResult:
    """Metadata for a repository discovered inside a group."""

    id: int
    name: str
    path_with_namespace: str
    web_url: str
    ssh_url: str
    http_url: str
    visibility: str
    archived: bool
    default_branch: str | None
    last_activity_at: str
    topics: list[str]
    star_count: int
    forks_count: int
    open_issues_count: int
    group_path: str
    fork: bool = False
    created_at: str | None = None


logger = logging.getLogger(__name__)


async def get_user_groups_graphql(client, username: str) -> list[dict]:
    """Fetch user groups via GraphQL — one query instead of paginated REST."""
    gql = await client._ensure_graphql_client()

    groups_list: list[dict] = []
    data = await gql.execute(GQL_USER_GROUPS, {"username": username})
    nodes = ((data.get("user") or {}).get("groups") or {}).get("nodes") or []
    seen: set[str] = set()
    for g in nodes:
        key = g.get("fullPath") or g.get("name") or ""
        if key in seen:
            continue
        seen.add(key)
        groups_list.append(
            {
                "name": g.get("name"),
                "full_path": g.get("fullPath"),
                "web_url": g.get("webUrl"),
                "visibility": g.get("visibility"),
                "members": (g.get("stats") or {}).get("members", 0),
            }
        )
    logger.info(f"[GraphQL/Groups] Fetched {len(groups_list)} groups for {username}")
    return groups_list


async def get_user_groups_async(client, user_id, username: str | None = None):
    """
    Async fetch all groups the user belongs to. Tries GraphQL first.
    """
    if username:
        try:
            return await get_user_groups_graphql(client, username)
        except Exception as exc:
            logger.warning(f"[GraphQL/Groups] Fast path failed, falling back to REST: {exc}")

    groups_list = []
    try:
        groups = await client._async_get_paginated(
            "/groups",
            params={"membership": "true", "min_access_level": 10},
            per_page=50,
            max_pages=10,
        )

        seen_ids = set()
        for g in groups:
            if g["id"] in seen_ids:
                continue
            seen_ids.add(g["id"])

            groups_list.append(
                {
                    "name": g.get("name"),
                    "full_path": g.get("full_path"),
                    "visibility": g.get("visibility"),
                }
            )
    except Exception as e:
        print(f"Error fetching groups: {e}")

    return groups_list


async def get_group_members_async(client, group_path: str, limit: int | None = None):
    """
    Async fetch members of a group given its URL-encoded path or ID.
    Uses /groups/{id}/members/all to get all inherited members as well.
    """
    members_list = []
    try:
        encoded_path = group_path.replace("/", "%2F")
        members = await client._async_get_paginated(
            f"/groups/{encoded_path}/members/all",
            params={},
            per_page=100,
            max_pages=100 if limit is None else (limit // 100) + 1,
        )

        gl = await client._ensure_rest_client()

        async def _fetch_member_email(m):
            uname = m.get("username")
            uid = m.get("id")
            if not uname and not uid:
                return ""

            email = ""
            try:
                # Attempt 1: Search by username via typed API
                if uname:
                    users_data = await _gl_list_users(gl, username=uname)
                    for u in users_data:
                        if u.username.lower() == str(uname).lower():
                            email = u.email or u.public_email or ""
                            if email:
                                break

                # Attempt 2: Fetch full profile by ID via typed API
                if not email and uid:
                    full_user = await _gl_get_user(gl, uid)
                    email = full_user.email or full_user.public_email or ""
            except Exception:
                pass
            return email

        # Fetch emails with bounded concurrency via fanout
        members_to_process = members[:limit] if limit else members

        async def _aiter_members():
            for m in members_to_process:
                yield m

        emails = []
        async for email in fanout(_aiter_members(), _fetch_member_email, concurrency=5):
            emails.append(email)

        for i, m in enumerate(members_to_process):
            members_list.append(
                {
                    "id": m.get("id"),
                    "username": m.get("username"),
                    "name": m.get("name"),
                    "email": emails[i],
                    "avatar_url": m.get("avatar_url"),
                    "web_url": m.get("web_url"),
                }
            )
    except Exception as e:
        print(f"Error fetching group members: {e}")

    return members_list


async def scan_group_repos(
    client,
    group: str,
    *,
    include_subgroups: bool = True,
    include_archived: bool = False,
    include_forks: bool = False,
    visibility: str | None = None,
) -> list[RepoDiscoveryResult]:
    """
    Scan all repositories in a group, returning rich metadata in one pass.
    Adapted from glabflow a7 GroupsAPI.scan_repos.

    Args:
        group: Group path (e.g. "myorg" or "myorg/subgroup")
        include_subgroups: Include projects from subgroups (default True)
        include_archived: Include archived repositories (default False)
        include_forks: Include forked repositories (default False)
        visibility: Filter by "public", "internal", or "private"

    Returns:
        List of RepoDiscoveryResult with URLs and metadata
    """
    from urllib.parse import quote

    encoded = quote(group, safe="")
    params: dict[str, Any] = {
        "statistics": "true",
        "order_by": "last_activity_at",
        "sort": "desc",
    }
    if include_subgroups:
        params["include_subgroups"] = "true"
    if visibility:
        params["visibility"] = visibility

    repos: list[RepoDiscoveryResult] = []
    try:
        projects = await client._async_get_paginated(
            f"/groups/{encoded}/projects",
            params=params,
            per_page=100,
            max_pages=50,
        )
        for proj in projects:
            if not include_archived and proj.get("archived"):
                continue
            if not include_forks and proj.get("forked_from_project"):
                continue
            repos.append(
                RepoDiscoveryResult(
                    id=proj.get("id", 0),
                    name=proj.get("name", ""),
                    path_with_namespace=proj.get("path_with_namespace", ""),
                    web_url=proj.get("web_url", ""),
                    ssh_url=proj.get("ssh_url_to_repo", ""),
                    http_url=proj.get("http_url_to_repo", ""),
                    visibility=proj.get("visibility", "private"),
                    archived=proj.get("archived", False),
                    default_branch=proj.get("default_branch"),
                    last_activity_at=proj.get("last_activity_at", ""),
                    topics=proj.get("topics") or [],
                    star_count=proj.get("star_count", 0),
                    forks_count=proj.get("forks_count", 0),
                    open_issues_count=proj.get("open_issues_count", 0),
                    group_path=group,
                    fork=bool(proj.get("forked_from_project")),
                    created_at=proj.get("created_at"),
                )
            )
    except Exception as e:
        logger.error(f"[scan_group_repos] Error scanning group '{group}': {e}")

    logger.info(f"[scan_group_repos] Found {len(repos)} repos in group '{group}'")
    return repos


def get_group_members(client, group_path: str, limit: int | None = None):
    """Sync wrapper — delegates to get_group_members_async via the bridge loop."""
    from internship_activity_tracker.infrastructure.gitlab.bridge import run_on_loop

    return run_on_loop(get_group_members_async(client, group_path, limit), timeout=60)
