from __future__ import annotations

from typing import Any

from internship_activity_tracker.infrastructure.gitlab import batch as batch_engine


def _parse_team_members(team_members: str | None) -> list[str]:
    if not team_members:
        return []
    return [member.strip() for member in team_members.split(",") if member and member.strip()]


def calculate_team_member_contributions(
    client: Any,
    *,
    hackathon_id: int,
    project_id: int,
    project_path: str | None,
    start_date: str | None,
    end_date: str | None,
    team_members: str | None,
) -> dict[str, Any]:
    if client is None:
        return {
            "hackathon_id": hackathon_id,
            "project_id": project_id,
            "project_path": project_path or "",
            "start_date": start_date,
            "end_date": end_date,
            "members": [],
        }

    usernames = _parse_team_members(team_members)
    if not usernames:
        return {
            "hackathon_id": hackathon_id,
            "project_id": project_id,
            "project_path": project_path or "",
            "start_date": start_date,
            "end_date": end_date,
            "members": [],
        }

    raw_results = batch_engine.process_batch_users(
        client,
        usernames,
        since=start_date,
        until=end_date,
        overrides=None,
    )

    member_rows: list[dict[str, Any]] = []
    for result in raw_results:
        username = result.get("username") or ""
        if not username:
            continue
        if result.get("status") != "Success":
            member_rows.append(
                {
                    "username": username,
                    "commits": 0,
                    "mrs": 0,
                    "issues": 0,
                    "raw_score": 0.0,
                    "percentage": 0.0,
                }
            )
            continue

        data = result.get("data") or {}
        commit_stats = data.get("commit_stats") or {}
        mr_stats = data.get("mr_stats") or {}
        issue_stats = data.get("issue_stats") or {}

        commits = int(commit_stats.get("total", 0) or 0)
        mrs = int(mr_stats.get("total", 0) or 0)
        issues = int(issue_stats.get("total", 0) or 0)
        raw_score = float(commits + mrs + issues)
        member_rows.append(
            {
                "username": username,
                "commits": commits,
                "mrs": mrs,
                "issues": issues,
                "raw_score": raw_score,
                "percentage": 0.0,
            }
        )

    total_score = sum(float(row["raw_score"]) for row in member_rows)
    if total_score > 0:
        for row in member_rows:
            row["percentage"] = round((float(row["raw_score"]) / total_score) * 100.0, 2)
    else:
        for row in member_rows:
            row["percentage"] = 0.0

    member_rows.sort(key=lambda row: row["raw_score"], reverse=True)

    return {
        "hackathon_id": hackathon_id,
        "project_id": project_id,
        "project_path": project_path or "",
        "start_date": start_date,
        "end_date": end_date,
        "members": member_rows,
    }
