from __future__ import annotations

from sqlalchemy import false, select
from sqlalchemy.orm import selectinload

from internship_activity_tracker.application import team_service, user_service
from internship_activity_tracker.application.access import can_access_batch
from internship_activity_tracker.application.exceptions import ForbiddenError, NotFoundError
from internship_activity_tracker.infrastructure.gitlab import batch as batch_engine
from internship_activity_tracker.infrastructure.models import Batch, Team, User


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


def _aggregate_member_totals(member_rows: list[dict]) -> dict:
    totals = _aggregate_totals(member_rows)
    totals["total_score"] = totals.pop("team_score")
    return totals


def _user_metadata(user: User) -> dict:
    return {
        "user_id": user.id,
        "name": user.name,
        "corpus_username": user.corpus_username,
        "team_id": user.team_id,
        "team_name": user.team.name if user.team else "",
        "batch_id": user.batch_id,
        "batch_name": user.batch.name if user.batch else "",
        "institution_id": user.institution_id or "",
        "institution_name": user.institution_name or "",
    }


def _fetch_member_rows(
    session,
    client,
    users: list[User],
    *,
    since: str | None,
    until: str | None,
    allowed_usernames: list[str] | None,
) -> list[dict]:
    allowed = set(allowed_usernames) if allowed_usernames is not None else None
    users = [user for user in users if user.gitlab_username and (allowed is None or user.gitlab_username in allowed)]
    usernames = [user.gitlab_username for user in users if user.gitlab_username]
    metadata_by_username = {user.gitlab_username: _user_metadata(user) for user in users if user.gitlab_username}

    if not usernames:
        return []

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
        username = row.get("username")
        if isinstance(username, str):
            row.update(metadata_by_username.get(username, {}))
        member_rows.append(row)

    member_rows.sort(key=lambda row: row.get("score", 0), reverse=True)
    for index, row in enumerate(member_rows, start=1):
        row["rank"] = index
    return member_rows


def _member_leaderboard_response(scope: dict, members: list[dict]) -> dict:
    return {
        "scope": scope,
        "members": members,
        "totals": _aggregate_member_totals(members),
    }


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


def analyze_team_members(
    session,
    client,
    actor,
    team_id: int,
    *,
    since: str | None,
    until: str | None,
    allowed_usernames: list[str] | None,
) -> dict:
    team = session.scalar(
        select(Team)
        .options(
            selectinload(Team.batch),
            selectinload(Team.members).selectinload(User.batch),
            selectinload(Team.members).selectinload(User.team),
        )
        .where(Team.id == team_id)
    )
    if team is None:
        raise NotFoundError("Team not found.")
    if not can_access_batch(session, actor, team.batch_id):
        raise ForbiddenError("You do not have access to this team.")

    members = _fetch_member_rows(
        session, client, list(team.members), since=since, until=until, allowed_usernames=allowed_usernames
    )
    return _member_leaderboard_response(
        {
            "type": "team",
            "id": str(team.id),
            "name": team.name,
            "team_id": team.id,
            "team_name": team.name,
            "batch_id": team.batch_id,
            "batch_name": team.batch.name if team.batch else "",
        },
        members,
    )


def analyze_batch_members(
    session,
    client,
    actor,
    batch_id: int,
    *,
    since: str | None,
    until: str | None,
    allowed_usernames: list[str] | None,
) -> dict:
    batch = session.get(Batch, batch_id)
    if batch is None:
        raise NotFoundError("Batch not found.")
    if not can_access_batch(session, actor, batch_id):
        raise ForbiddenError("You do not have access to this batch.")

    users = session.scalars(
        select(User)
        .options(selectinload(User.batch), selectinload(User.team))
        .where(User.batch_id == batch_id)
        .order_by(User.name)
    ).all()
    members = _fetch_member_rows(
        session, client, list(users), since=since, until=until, allowed_usernames=allowed_usernames
    )
    return _member_leaderboard_response(
        {
            "type": "batch",
            "id": str(batch.id),
            "name": batch.name,
            "batch_id": batch.id,
            "batch_name": batch.name,
        },
        members,
    )


def analyze_college_members(
    session,
    client,
    actor,
    institution_id: str,
    *,
    since: str | None,
    until: str | None,
    allowed_usernames: list[str] | None,
) -> dict:
    institution_id = institution_id.strip()
    query = (
        select(User)
        .options(selectinload(User.batch), selectinload(User.team))
        .where(User.institution_id == institution_id)
        .order_by(User.name)
    )
    if actor.role == "mentor":
        allowed_batch_ids = [assignment.batch_id for assignment in actor.mentor_batches]
        query = query.where(User.batch_id.in_(allowed_batch_ids)) if allowed_batch_ids else query.where(false())

    users = list(session.scalars(query).all())
    institution_name = next((user.institution_name for user in users if user.institution_name), "")
    members = _fetch_member_rows(session, client, users, since=since, until=until, allowed_usernames=allowed_usernames)
    return _member_leaderboard_response(
        {
            "type": "college",
            "id": institution_id,
            "name": institution_name or institution_id,
            "institution_id": institution_id,
            "institution_name": institution_name,
        },
        members,
    )
