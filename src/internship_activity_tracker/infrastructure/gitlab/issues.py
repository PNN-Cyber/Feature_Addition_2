import asyncio
import logging
import os

import msgspec

try:
    from glabflow._retry import default_retry
    from glabflow.models.issues import Issue
except Exception:  # pragma: no cover - optional dependency for local dev paths

    def default_retry(func):
        return func

    Issue = dict

from internship_activity_tracker.infrastructure.gitlab._helpers import parse_gid
from internship_activity_tracker.infrastructure.gitlab.graphql_queries import (
    GQL_USER_ISSUES_ASSIGNED,
    GQL_USER_ISSUES_AUTHORED,
)

logger = logging.getLogger(__name__)

_issue_list_decoder = msgspec.json.Decoder(list[Issue])
ISSUES_GRAPHQL_TIMEOUT_SECONDS = max(
    1.0,
    float(os.getenv("GITLAB_ISSUES_GRAPHQL_TIMEOUT_SECONDS", "8")),
)


@default_retry
async def _stream_authored_issues(gl, user_id: int, **params) -> list[Issue]:
    results = []
    async for issue in gl.issues.stream_for_user(user_id, **params):
        results.append(issue)
    return results


@default_retry
async def _stream_assigned_issues(gl, **params) -> list[Issue]:
    results = []
    async for page in gl.paginate("issues", **params):
        results.extend(_issue_list_decoder.decode(page))
    return results


async def get_user_issues_graphql(
    client,
    username: str,
    since: str | None = None,
    until: str | None = None,
    project_ids: list | None = None,
) -> tuple[list[dict], dict]:
    """
    Fetch authored + assigned issues via GraphQL (~2 parallel queries).
    Returns (issues_list, stats) matching get_user_issues_async() shape exactly.
    """
    gql = await client._ensure_graphql_client()

    issues_dict: dict[int, dict] = {}
    pid_set = set(project_ids) if project_ids else None
    stats = {"total": 0, "opened": 0, "closed": 0, "assigned": 0}

    def _node_to_issue(node: dict, role: str, is_assigned: bool) -> tuple[int, dict]:
        issue_int_id = parse_gid(node.get("id")) or 0
        project_int_id = parse_gid(node.get("projectId"))
        state = node.get("state") or ""
        labels = [n["title"] for n in (node.get("labels") or {}).get("nodes", [])]
        milestone = {"title": node["milestone"]["title"]} if node.get("milestone") else None
        time_spent = node.get("totalTimeSpent") or 0
        tl_nodes = (node.get("timelogs") or {}).get("nodes") or []
        embedded_timelogs = [
            {"time_spent": t.get("timeSpent") or 0, "spent_at": t.get("spentAt"), "summary": None}
            for t in tl_nodes
            if (t.get("timeSpent") or 0) > 0
        ]
        return issue_int_id, {
            "id": issue_int_id,
            "iid": node.get("iid"),
            "title": node.get("title"),
            "description": node.get("description"),
            "project_id": project_int_id,
            "web_url": node.get("webUrl"),
            "state": state,
            "created_at": node.get("createdAt"),
            "closed_at": node.get("closedAt"),
            "assigned": is_assigned,
            "role": role,
            "labels": labels,
            "milestone": milestone,
            "time_stats": {"total_time_spent": time_spent},
            "timelogs": embedded_timelogs,
            "_username": username,
        }

    cutoff = since[:10] if since else None

    async def _paginate_authored() -> None:
        async for node in gql.stream(
            GQL_USER_ISSUES_AUTHORED,
            connection_path=["issues"],
            variables={"username": username},
            page_size=100,
        ):
            iid, issue = _node_to_issue(node, "Author", False)
            if cutoff:
                updated = (issue.get("closed_at") or issue.get("created_at") or "")[:10]
                if updated and updated < cutoff:
                    break
            if pid_set is not None and issue["project_id"] not in pid_set:
                continue
            if iid in issues_dict:
                if issues_dict[iid]["role"] == "Assigned":
                    issues_dict[iid]["role"] = "Authored & Assigned"
            else:
                issues_dict[iid] = issue
                stats["total"] += 1
                if issue["state"] == "opened":
                    stats["opened"] += 1
                elif issue["state"] == "closed":
                    stats["closed"] += 1

    async def _paginate_assigned() -> None:
        async for node in gql.stream(
            GQL_USER_ISSUES_ASSIGNED,
            connection_path=["issues"],
            variables={"username": username},
            page_size=100,
        ):
            iid, issue = _node_to_issue(node, "Assigned", True)
            if cutoff:
                updated = (issue.get("closed_at") or issue.get("created_at") or "")[:10]
                if updated and updated < cutoff:
                    break
            if pid_set is not None and issue["project_id"] not in pid_set:
                continue
            stats["assigned"] += 1
            if iid in issues_dict:
                if issues_dict[iid]["role"] == "Author":
                    issues_dict[iid]["role"] = "Authored & Assigned"
            else:
                issues_dict[iid] = issue
                stats["total"] += 1
                if issue["state"] == "opened":
                    stats["opened"] += 1
                elif issue["state"] == "closed":
                    stats["closed"] += 1

    await asyncio.gather(_paginate_authored(), _paginate_assigned())
    logger.info(f"[GraphQL/Issues] Fetched {stats['total']} issues for {username}")
    return list(issues_dict.values()), stats


async def get_user_issues_async(client, user_id, username=None, since=None, until=None, project_ids=None):
    """
    Async fetch Issues. Tries GraphQL first, falls back to REST.
    """
    if username:
        try:
            return await asyncio.wait_for(
                get_user_issues_graphql(client, username, since, until, project_ids),
                timeout=ISSUES_GRAPHQL_TIMEOUT_SECONDS,
            )
        except Exception as exc:
            logger.warning(
                "[GraphQL/Issues] Fast path failed (%s), falling back to REST: %s",
                type(exc).__name__,
                exc,
            )

    issues_dict = {}
    stats = {"total": 0, "opened": 0, "closed": 0, "assigned": 0}
    pid_set = set(project_ids) if project_ids else None

    date_params: dict = {}
    if since:
        date_params["created_after"] = since
    if until:
        date_params["created_before"] = until

    gl = await client._ensure_rest_client()
    authored_items, assigned_items = await asyncio.gather(
        _stream_authored_issues(gl, user_id, scope="all", **date_params),
        _stream_assigned_issues(gl, assignee_id=user_id, scope="all", **date_params),
    )

    for items, is_assigned, role_label in [(authored_items, False, "Author"), (assigned_items, True, "Assigned")]:
        for item in items:
            if pid_set is not None and item.project_id not in pid_set:  # pyrefly: ignore [missing-attribute]
                continue

            if item.id in issues_dict:  # pyrefly: ignore [missing-attribute]
                existing_role = issues_dict[item.id]["role"]
                if existing_role != role_label and existing_role != "Authored & Assigned":
                    issues_dict[item.id]["role"] = "Authored & Assigned"
            else:
                state = item.state  # pyrefly: ignore [missing-attribute]
                issues_dict[item.id] = {
                    "id": item.id,  # pyrefly: ignore [missing-attribute]
                    "iid": item.iid,  # pyrefly: ignore [missing-attribute]
                    "title": item.title,  # pyrefly: ignore [missing-attribute]
                    "description": item.description,  # pyrefly: ignore [missing-attribute]
                    "project_id": item.project_id,  # pyrefly: ignore [missing-attribute]
                    "web_url": item.web_url,  # pyrefly: ignore [missing-attribute]
                    "state": state,
                    "created_at": item.created_at,  # pyrefly: ignore [missing-attribute]
                    "closed_at": item.closed_at,  # pyrefly: ignore [missing-attribute]
                    "assigned": is_assigned,
                    "role": role_label,
                    "labels": item.labels or [],  # pyrefly: ignore [missing-attribute]
                    "milestone": item.milestone,  # pyrefly: ignore [missing-attribute]
                    "time_stats": {"total_time_spent": item.total_time_spent or 0},  # pyrefly: ignore [missing-attribute]
                    "_username": username,
                }
                stats["total"] += 1
                if state == "opened":
                    stats["opened"] += 1
                elif state == "closed":
                    stats["closed"] += 1

            if is_assigned:
                stats["assigned"] += 1

    return list(issues_dict.values()), stats


def get_user_issues(client, user_id, username=None, since=None, until=None, project_ids=None):
    """
    Fetch Issues:
    - Authored Issues (GET /issues?author_id=:id)
    - Assigned Issues (GET /issues?assignee_id=:id)

    Returns:
      - issues_list
      - stats: {total, opened, closed, assigned}
    """
    issues_dict = {}
    stats = {"total": 0, "opened": 0, "closed": 0, "assigned": 0}
    pid_set = set(project_ids) if project_ids else None

    date_params: dict = {}
    if since:
        date_params["created_after"] = since
    if until:
        date_params["created_before"] = until

    def fetch_and_add(base_params: dict, is_assigned: bool = False, role_label: str = "Author") -> None:
        try:
            params = {**base_params, **date_params}
            items = client._get_paginated("/issues", params=params, per_page=50, max_pages=10)

            for item in items:
                if pid_set is not None and item.get("project_id") not in pid_set:
                    continue

                if item["id"] in issues_dict:
                    existing_role = issues_dict[item["id"]]["role"]
                    if existing_role != role_label and existing_role != "Authored & Assigned":
                        issues_dict[item["id"]]["role"] = "Authored & Assigned"
                else:
                    state = item.get("state")
                    issues_dict[item["id"]] = {
                        "id": item["id"],
                        "iid": item.get("iid"),
                        "title": item.get("title"),
                        "description": item.get("description"),
                        "project_id": item.get("project_id"),
                        "web_url": item.get("web_url"),
                        "state": state,
                        "created_at": item.get("created_at"),
                        "closed_at": item.get("closed_at"),
                        "assigned": is_assigned,
                        "role": role_label,
                        "labels": item.get("labels", []),
                        "milestone": item.get("milestone"),
                        "time_stats": item.get("time_stats", {}),
                        "_username": username,
                    }

                    stats["total"] += 1
                    if state == "opened":
                        stats["opened"] += 1
                    elif state == "closed":
                        stats["closed"] += 1

                if is_assigned:
                    stats["assigned"] += 1

        except Exception:
            pass

    # 1. Authored
    fetch_and_add({"author_id": user_id, "scope": "all"}, is_assigned=False, role_label="Author")
    # 2. Assigned
    fetch_and_add({"assignee_id": user_id, "scope": "all"}, is_assigned=True, role_label="Assigned")

    return list(issues_dict.values()), stats
