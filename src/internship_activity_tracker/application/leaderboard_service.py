from __future__ import annotations

from internship_activity_tracker.application import team_service, user_service
from internship_activity_tracker.application.access import can_access_batch
from internship_activity_tracker.application.exceptions import ForbiddenError
from internship_activity_tracker.infrastructure.gitlab import batch as batch_engine


def _calculate_score(total_commits: int, merged_mrs: int, total_mrs: int, issues_closed: int) -> int:
    return total_commits * 1 + merged_mrs * 5 + total_mrs * 2 + issues_closed * 3


def _build_member_row(result: dict) -> dict:
    username = result.get("username", "unknown")
    result_status = result.get("status", "Error")

    if result_status != "Success":
        return {
            "username": username,
            "status": result_status,
            "error": result.get("error", "Unknown error"),
        }

    data = result.get("data", {})
    commit_stats = data.get("commit_stats", {})
    mr_stats = data.get("mr_stats", {})
    issue_stats = data.get("issue_stats", {})

    total_commits = commit_stats.get("total", 0)
    total_mrs = mr_stats.get("total", 0)
    merged_mrs = mr_stats.get("merged", 0)
    issues_closed = issue_stats.get("closed", 0)

    return {
        "username": username,
        "status": result_status,
        "total_commits": total_commits,
        "morning_commits": commit_stats.get("morning_commits", 0),
        "afternoon_commits": commit_stats.get("afternoon_commits", 0),
        "mr_created": total_mrs,
        "mr_merged": merged_mrs,
        "mr_open": mr_stats.get("opened", 0),
        "mr_closed": mr_stats.get("closed", 0),
        "mr_assigned": mr_stats.get("assigned", 0),
        "issues_raised": issue_stats.get("total", 0),
        "issues_closed": issues_closed,
        "issues_assigned": issue_stats.get("assigned", 0),
        "groups": len(data.get("groups", [])),
        "score": _calculate_score(total_commits, merged_mrs, total_mrs, issues_closed),
    }


def _aggregate_totals(member_rows: list[dict]) -> dict:
    totals = {
        "total_commits": 0,
        "morning_commits": 0,
        "afternoon_commits": 0,
        "mr_created": 0,
        "mr_merged": 0,
        "mr_open": 0,
        "mr_closed": 0,
        "mr_assigned": 0,
        "issues_raised": 0,
        "issues_closed": 0,
        "issues_assigned": 0,
        "team_score": 0,
    }
    for row in member_rows:
        totals["total_commits"] += row.get("total_commits", 0)
        totals["morning_commits"] += row.get("morning_commits", 0)
        totals["afternoon_commits"] += row.get("afternoon_commits", 0)
        totals["mr_created"] += row.get("mr_created", 0)
        totals["mr_merged"] += row.get("mr_merged", 0)
        totals["mr_open"] += row.get("mr_open", 0)
        totals["mr_closed"] += row.get("mr_closed", 0)
        totals["mr_assigned"] += row.get("mr_assigned", 0)
        totals["issues_raised"] += row.get("issues_raised", 0)
        totals["issues_closed"] += row.get("issues_closed", 0)
        totals["issues_assigned"] += row.get("issues_assigned", 0)
        totals["team_score"] += row.get("score", 0)
    return totals


def list_teams_for_leaderboard(session, actor) -> list[dict]:
    teams = team_service.list_teams(session, actor, active_only=False)
    result = []
    for team in teams:
        members = team_service.list_team_members(session, actor, team["id"])
        result.append(
            {
                "team_name": team["name"],
                "project_name": "",
                "members": [
                    {"username": member["gitlab_username"]} for member in members if member.get("gitlab_username")
                ],
                "scope": "all",
            }
        )
    return result


def _build_gitlab_overrides(session, usernames: list[str]) -> dict:
    user_map = user_service.get_users_by_usernames(session, usernames)
    overrides: dict = {}
    for username in usernames:
        user = user_map.get(username)
        if user:
            global_email = (user.get("global_email") or "").strip() or None
            global_username = (user.get("global_username") or "").strip() or None
            if global_email or global_username:
                overrides[username] = {
                    "override_email": global_email,
                    "override_username": global_username,
                }
    return overrides


def analyze_team_members(session, client, actor, team_id: int, *, since: str | None, until: str | None) -> list[dict]:
    team = team_service.get_team(session, actor, team_id)
    if actor.role != "admin" and not (actor.role == "mentor" and can_access_batch(session, actor, team["batch_id"])):
        raise ForbiddenError("You do not have access to this team.")

    members = team_service.list_team_members(session, actor, team_id)
    member_by_username = {
        member["gitlab_username"]: member for member in members if member.get("gitlab_username", "").strip()
    }
    usernames = list(member_by_username)

    if not usernames:
        return []

    overrides = _build_gitlab_overrides(session, usernames)
    try:
        raw_results = batch_engine.process_batch_users(
            client,
            usernames,
            since=since,
            until=until,
            overrides=overrides or None,
        )
    except Exception as exc:
        raw_results = [{"username": username, "status": "Error", "error": str(exc)} for username in usernames]

    member_rows = []
    for result in raw_results:
        if not result:
            continue
        row = _build_member_row(result)
        member = member_by_username.get(row["username"], {})
        member_rows.append(
            {
                "member_id": str(member.get("id", "")),
                "name": member.get("name", ""),
                **row,
            }
        )

    member_rows.sort(key=lambda row: row.get("score", 0), reverse=True)
    for rank, row in enumerate(member_rows, start=1):
        row["rank"] = rank
    return member_rows


def analyze_teams(
    session, client, teams: list, *, since: str | None, until: str | None, allowed_usernames: list[str] | None
) -> list[dict]:
    allowed = set(allowed_usernames) if allowed_usernames is not None else None
    team_results: list[dict] = []

    for team in teams:
        usernames = [member.username for member in team.members if member.username.strip()]
        if allowed is not None:
            usernames = [username for username in usernames if username in allowed]

        if not usernames:
            team_results.append(
                {
                    "team_name": team.team_name,
                    "project_name": team.project_name,
                    "members": [],
                    "totals": _aggregate_totals([]),
                }
            )
            continue

        overrides = _build_gitlab_overrides(session, usernames)

        try:
            raw_results = batch_engine.process_batch_users(
                client,
                usernames,
                since=since,
                until=until,
                overrides=overrides or None,
            )
        except Exception as exc:
            raw_results = [{"username": username, "status": "Error", "error": str(exc)} for username in usernames]

        member_rows = [_build_member_row(result) for result in raw_results if result]
        member_rows.sort(key=lambda row: row.get("score", 0), reverse=True)
        team_results.append(
            {
                "team_name": team.team_name,
                "project_name": team.project_name,
                "members": member_rows,
                "totals": _aggregate_totals(member_rows),
            }
        )

    team_results.sort(key=lambda row: row["totals"]["team_score"], reverse=True)
    return team_results
