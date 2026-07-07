"""
Code breadth metric (#106).

Counts distinct GitLab projects an intern has contributed to (via commits,
merge requests, or issues) beyond their team's primary/assigned project(s).

No new GitLab integration: reuses data already fetched by
process_single_user_async() (commits, mrs, issues, projects list).
"""

from __future__ import annotations


def _project_id_from_name(name_with_namespace: str, name_to_id: dict[str, int]) -> int | None:
    """Commits only carry project_name (no project_id) — resolve via the user's project list."""
    return name_to_id.get(name_with_namespace)


def compute_code_breadth(
    *,
    commits: list[dict],
    mrs: list[dict],
    issues: list[dict],
    projects_list: list[dict],
    primary_project_ids: list[int] | None,
) -> dict:
    """
    Compute distinct_projects_contributed_to, excluding the team's primary project(s).

    Args:
        commits: from commit_stats/all_commits — each has 'project_name' (no id).
        mrs: each has 'project_id'.
        issues: each has 'project_id'.
        projects_list: the user's full project list (from projs["all"]), used to map
            commit project_name -> project_id since commits don't carry project_id.
        primary_project_ids: the team/batch's assigned project id(s) to exclude.
            Sourced the same way other fetches scope to a team's project
            (see batch_service.py / infrastructure/gitlab/batch.py project_ids param).

    Returns:
        {
            "distinct_projects_contributed_to": int,
            "project_ids": list[int],  # the distinct non-primary project ids found
        }
    """
    primary_set = set(primary_project_ids or [])

    name_to_id: dict[str, int] = {}
    for p in projects_list or []:
        pname = p.get("name_with_namespace")
        pid = p.get("id")
        if isinstance(pname, str) and isinstance(pid, int):
            name_to_id[pname] = pid

    touched: set[int] = set()

    for mr in mrs or []:
        pid = mr.get("project_id")
        if pid is not None:
            touched.add(pid)

    for issue in issues or []:
        pid = issue.get("project_id")
        if pid is not None:
            touched.add(pid)

    for c in commits or []:
        pid = _project_id_from_name(c.get("project_name", ""), name_to_id)
        if pid is not None:
            touched.add(pid)

    distinct = touched - primary_set

    return {
        "distinct_projects_contributed_to": len(distinct),
        "project_ids": sorted(distinct),
    }
