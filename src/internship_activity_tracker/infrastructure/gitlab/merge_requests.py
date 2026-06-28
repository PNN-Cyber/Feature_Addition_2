import asyncio
import logging
import re
from datetime import datetime, timezone

from glabflow.graphql.builder import query as build_query

from internship_activity_tracker.infrastructure.gitlab._helpers import parse_gid
from internship_activity_tracker.infrastructure.gitlab.description_quality import analyze_description

logger = logging.getLogger(__name__)


def _build_mr_query(role: str) -> str:
    """Build a conservative user-scoped MR query compatible with this GitLab GraphQL schema."""
    connection_name = "authoredMergeRequests" if role == "Authored" else "assignedMergeRequests"
    q = (
        build_query(f"GetUser{role}MergeRequests")
        .arg("username", "$username", "String!")
        .arg("after", "$after", "String")
        .arg("first", "$first", "Int")
        .arg("state", "$state", "MergeRequestState")
    )
    user_f = q.field("user", args={"username": "$username"})
    mrs_f = user_f.field(
        connection_name,
        args={
            "after": "$after",
            "first": "$first",
            "state": "$state",
        },
    )
    mrs_f.field("pageInfo", fields=["hasNextPage", "endCursor"])
    nodes_f = mrs_f.field("nodes")
    for field_name in (
        "id",
        "iid",
        "title",
        "description",
        "state",
        "webUrl",
        "createdAt",
        "mergedAt",
        "closedAt",
        "updatedAt",
        "draft",
        "totalTimeSpent",
        "upvotes",
        "userNotesCount",
    ):
        nodes_f.field(field_name)
    nodes_f.field("author", fields=["username", "name"])
    if role == "Assigned":
        assignees_f = nodes_f.field("assignees")
        assignees_f.field("nodes", fields=["username", "name"])
    nodes_f.field("approvedBy").field("nodes", fields=["username"])
    nodes_f.field("reviewers").field("nodes", fields=["username"])
    nodes_f.field("mergeUser", fields=["username"])
    nodes_f.field("headPipeline", fields=["status"])
    project_f = nodes_f.field("project", fields=["fullPath", "name"])
    project_f.field("id")
    # pyrefly: ignore [bad-argument-type]
    commits = nodes_f.field("commits", args={"first": 100})
    commits.field("nodes", fields=["title", "sha"])
    # pyrefly: ignore [bad-argument-type]
    timelogs = nodes_f.field("timelogs", args={"first": 100})
    timelogs.field("nodes", fields=["timeSpent", "spentAt", "createdAt"])
    return q.build()


def _mr_node_to_dict(node: dict, role: str, username: str | None) -> tuple[int, dict]:
    """Normalize a GraphQL MR node into the standard MR dict shape. Returns (int_id, mr_dict)."""

    mr_int_id = parse_gid(node.get("id")) or 0
    project_int_id = parse_gid((node.get("project") or {}).get("id"))
    state = node.get("state") or ""
    desc = node.get("description") or ""
    desc_quality = analyze_description(desc)

    pipeline = node.get("headPipeline")
    head_pipeline = {"status": pipeline["status"]} if pipeline else None
    time_spent = node.get("totalTimeSpent") or 0

    commit_nodes = (node.get("commits") or {}).get("nodes") or []
    commit_msgs = [c.get("title", "") or "" for c in commit_nodes]

    tl_nodes = (node.get("timelogs") or {}).get("nodes") or []
    embedded_timelogs = [
        {"time_spent": t.get("timeSpent") or 0, "spent_at": t.get("spentAt") or t.get("createdAt"), "summary": None}
        for t in tl_nodes
        if (t.get("timeSpent") or 0) > 0
    ]

    return mr_int_id, {
        "id": mr_int_id,
        "iid": node.get("iid"),
        "title": node.get("title"),
        "description": desc,
        "project_id": project_int_id,
        "project_path": (node.get("project") or {}).get("fullPath"),
        "web_url": node.get("webUrl"),
        "state": state,
        "created_at": node.get("createdAt"),
        "merged_at": node.get("mergedAt"),
        "closed_at": node.get("closedAt"),
        "role": role,
        "author": {"username": (node.get("author") or {}).get("username")},
        "draft": node.get("draft", False),
        "merge_user": (node.get("mergeUser") or {}).get("username"),
        "approved_by": [u.get("username") for u in ((node.get("approvedBy") or {}).get("nodes") or [])],
        "reviewers": [u.get("username") for u in ((node.get("reviewers") or {}).get("nodes") or [])],
        "upvotes": node.get("upvotes") or 0,
        "user_notes_count": node.get("userNotesCount") or 0,
        "time_stats": {"total_time_spent": time_spent},
        "head_pipeline": head_pipeline,
        "desc_score": desc_quality["description_score"],
        "quality": desc_quality["quality_label"],
        "feedback": desc_quality["feedback"],
        "_username": username,
        "_commit_msgs": commit_msgs,
        "_commit_nodes": commit_nodes,
        "timelogs": embedded_timelogs,
    }


_SEMANTIC_RE = re.compile(r"^(feat|fix|chore|docs|style|refactor|perf|test|build|ci|revert)(\(.*?\))?!?:")


def _has_semantic_commit(commit_msgs: list[str], title: str) -> bool:
    if commit_msgs:
        return any(_SEMANTIC_RE.match(m.lower()) for m in commit_msgs)
    return bool(_SEMANTIC_RE.match(title.lower()))


def check_mr_compliance(mr: dict) -> tuple[str, dict]:
    """
    Evaluate MR compliance metrics using ONLY data already in the MR dict.
    ZERO additional API calls.
    Uses the richer inline fields (draft, approvedBy, reviewers, mergeUser)
    that were added to the GraphQL query in Phase 2.
    """
    uname = mr.get("_username", "unknown")

    flags: dict[str, bool | int] = {
        "is_merged": mr.get("state") == "merged",
        "is_closed": mr.get("state") == "closed",
        "is_terminal": mr.get("state") in ("merged", "closed"),
        "no_desc": False,
        "no_issues": False,
        "no_time": False,
        "failed_pipe": False,
        "no_semantic_commits": False,
        "no_internal_review": False,
        "no_approval": False,
        "is_draft": mr.get("draft", False),
        "is_self_merged": False,
        "no_unit_tests": False,
        "merge_gt_2_days": False,
        "merge_gt_1_week": False,
    }

    try:
        desc = mr.get("description") or ""
        if not str(desc).strip():
            flags["no_desc"] = True

        pipeline = mr.get("head_pipeline") or {}
        if pipeline.get("status") == "failed":
            flags["failed_pipe"] = True

        ts = mr.get("time_stats") or {}
        if isinstance(ts, dict) and ts.get("total_time_spent", 0) == 0:
            flags["no_time"] = True

        commit_msgs = mr.get("_commit_msgs") or []
        title = mr.get("title", "")
        flags["no_semantic_commits"] = not _has_semantic_commit(commit_msgs, title)

        reviewers = mr.get("reviewers") or []
        flags["no_internal_review"] = len(reviewers) == 0

        approved = mr.get("approved_by") or []
        flags["no_approval"] = len(approved) == 0

        merge_user = mr.get("merge_user")
        author = (mr.get("author") or {}).get("username")
        flags["is_self_merged"] = bool(merge_user and author and merge_user == author)

        content = f"{title} {desc}"
        flags["no_issues"] = not bool(re.search(r"#\d+|issue\s*#?\d+|\[\d+\]", content, re.IGNORECASE))

        flags["no_unit_tests"] = not (
            bool(re.search(r"test|spec", title, re.IGNORECASE))
            or any("test" in m.lower() or "spec" in m.lower() for m in commit_msgs)
        )

        created_s = mr.get("created_at")
        merged_s = mr.get("merged_at") or mr.get("closed_at")
        if created_s and merged_s:
            created_dt = datetime.strptime(created_s[:19], "%Y-%m-%dT%H:%M:%S").replace(tzinfo=timezone.utc)
            end_dt = datetime.strptime(merged_s[:19], "%Y-%m-%dT%H:%M:%S").replace(tzinfo=timezone.utc)
            diff = (end_dt - created_dt).total_seconds() / 86400
            if diff > 2:
                flags["merge_gt_2_days"] = True
            if diff > 7:
                flags["merge_gt_1_week"] = True
    except Exception:
        pass

    return uname, flags


async def get_user_mrs_graphql(
    client,
    username: str,
    since: str | None = None,
    until: str | None = None,
    project_ids: list[int] | None = None,
) -> tuple[list[dict], dict]:
    """Fetch merge requests for a user via GraphQL (authored + assigned)."""
    gql = await client._ensure_graphql_client()
    mrs_dict: dict[int, dict] = {}
    pid_set = set(project_ids) if project_ids else None
    stats = {"total": 0, "merged": 0, "closed": 0, "opened": 0, "pending": 0, "assigned": 0}
    cutoff = since[:10] if since else None

    authored_query = _build_mr_query("Authored")
    assigned_query = _build_mr_query("Assigned")

    async def _paginate_authored() -> None:
        async for node in gql.stream(
            str(authored_query),
            connection_path=["user", "authoredMergeRequests"],
            variables={"username": username},
            page_size=100,
        ):
            if cutoff:
                updated = (node.get("updatedAt") or "")[:10]
                if updated and updated < cutoff:
                    break
            mr_int_id, mr = _mr_node_to_dict(node, "Authored", username)
            if pid_set is not None and mr["project_id"] not in pid_set:
                continue
            if mr_int_id in mrs_dict:
                if mrs_dict[mr_int_id]["role"] == "Assigned":
                    mrs_dict[mr_int_id]["role"] = "Authored & Assigned"
                continue
            mrs_dict[mr_int_id] = mr
            s = mr.get("state", "")
            if s == "merged":
                stats["merged"] += 1
            elif s == "closed":
                stats["closed"] += 1
            else:
                stats["opened"] += 1
                stats["pending"] += 1
            stats["total"] += 1

    async def _paginate_assigned() -> None:
        async for node in gql.stream(
            str(assigned_query),
            connection_path=["user", "assignedMergeRequests"],
            variables={"username": username},
            page_size=100,
        ):
            if cutoff:
                updated = (node.get("updatedAt") or "")[:10]
                if updated and updated < cutoff:
                    break
            mr_int_id, mr = _mr_node_to_dict(node, "Assigned", username)
            if pid_set is not None and mr["project_id"] not in pid_set:
                continue
            stats["assigned"] += 1
            if mr_int_id in mrs_dict:
                if mrs_dict[mr_int_id]["role"] == "Authored":
                    mrs_dict[mr_int_id]["role"] = "Authored & Assigned"
                continue
            mrs_dict[mr_int_id] = mr
            s = mr.get("state", "")
            if s == "merged":
                stats["merged"] += 1
            elif s == "closed":
                stats["closed"] += 1
            else:
                stats["opened"] += 1
                stats["pending"] += 1
            stats["total"] += 1

    await asyncio.gather(_paginate_authored(), _paginate_assigned())

    mrs_list = sorted(mrs_dict.values(), key=lambda x: x.get("created_at") or "")
    logger.info("[glabflow/GQL/MRs] %s: %d authored+assigned MRs returned", username, len(mrs_list))
    return mrs_list, stats


async def get_user_mrs_async(
    client,
    user_id: int | None = None,
    username: str | None = None,
    since: str | None = None,
    until: str | None = None,
    project_ids: list[int] | None = None,
) -> tuple[list[dict], dict]:
    """Fetch merge requests for a user via GraphQL only."""
    if not username:
        return [], {"total": 0}
    try:
        return await get_user_mrs_graphql(client, username, since=since, until=until, project_ids=project_ids)
    except Exception as exc:
        logger.warning("[MRs] GraphQL failed for %s: %s", username, exc)
        return [], {"total": 0}


def get_user_mrs(
    client,
    user_id: int | None = None,
    username: str | None = None,
    since: str | None = None,
    until: str | None = None,
    project_ids: list[int] | None = None,
) -> tuple[list[dict], dict]:
    """Sync entry point — runs get_user_mrs_async on the bridge loop."""
    from internship_activity_tracker.infrastructure.gitlab.bridge import run_on_loop

    return run_on_loop(
        get_user_mrs_async(
            client, user_id=user_id, username=username, since=since, until=until, project_ids=project_ids
        ),
        timeout=120,
    )
