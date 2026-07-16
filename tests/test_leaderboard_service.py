from types import SimpleNamespace
from typing import cast

from internship_activity_tracker.application import leaderboard_service
from internship_activity_tracker.infrastructure.models import User


def _user(username: str, *, name: str = "User") -> User:
    batch = SimpleNamespace(id=10, name="Batch A")
    team = SimpleNamespace(id=20, name="Team Alpha")
    return cast(
        User,
        SimpleNamespace(
            id=len(username),
            name=name,
            corpus_username=f"{username}_corpus",
            gitlab_username=username,
            global_username="",
            global_email="",
            team_id=team.id,
            team=team,
            batch_id=batch.id,
            batch=batch,
            institution_id="college-1",
            institution_name="College One",
        ),
    )


def test_fetch_member_rows_reuses_member_builder_and_ranks(monkeypatch):
    captured = {}

    def fake_get_users_by_usernames(_session, usernames):
        return {username: {"global_email": "", "global_username": ""} for username in usernames}

    def fake_process_batch_users(_client, usernames, *, since, until, overrides):
        captured.update({"usernames": usernames, "since": since, "until": until, "overrides": overrides})
        return [
            {
                "username": "alice",
                "status": "Success",
                "data": {
                    "commit_stats": {"total": 2, "morning_commits": 1, "afternoon_commits": 1},
                    "mr_stats": {"total": 1, "merged": 0, "opened": 1, "closed": 0, "assigned": 0},
                    "issue_stats": {"total": 0, "closed": 0, "assigned": 0},
                    "groups": [],
                },
            },
            {
                "username": "bob",
                "status": "Success",
                "data": {
                    "commit_stats": {"total": 1, "morning_commits": 0, "afternoon_commits": 1},
                    "mr_stats": {"total": 2, "merged": 1, "opened": 1, "closed": 0, "assigned": 0},
                    "issue_stats": {"total": 1, "closed": 1, "assigned": 0},
                    "groups": ["g1"],
                },
            },
        ]

    monkeypatch.setattr(leaderboard_service.user_service, "get_users_by_usernames", fake_get_users_by_usernames)
    monkeypatch.setattr(leaderboard_service.batch_engine, "process_batch_users", fake_process_batch_users)

    rows = leaderboard_service._fetch_member_rows(
        object(),
        object(),
        [_user("alice", name="Alice"), _user("bob", name="Bob"), _user("charlie", name="Charlie")],
        since="2026-06-01T00:00:00Z",
        until="2026-06-30T23:59:59Z",
        allowed_usernames=["alice", "bob"],
    )

    assert captured == {
        "usernames": ["alice", "bob"],
        "since": "2026-06-01T00:00:00Z",
        "until": "2026-06-30T23:59:59Z",
        "overrides": None,
    }
    assert [row["username"] for row in rows] == ["bob", "alice"]
    assert [row["rank"] for row in rows] == [1, 2]
    assert rows[0]["score"] == 13
    assert rows[0]["name"] == "Bob"
    assert rows[0]["team_name"] == "Team Alpha"
    assert rows[0]["batch_name"] == "Batch A"
    assert rows[0]["institution_name"] == "College One"


def test_member_leaderboard_response_uses_total_score():
    response = leaderboard_service._member_leaderboard_response(
        {"type": "batch", "id": "10", "name": "Batch A"},
        [{"score": 13, "total_commits": 1}, {"score": 4, "total_commits": 2}],
    )

    assert response["scope"] == {"type": "batch", "id": "10", "name": "Batch A"}
    assert response["totals"]["total_score"] == 17
    assert response["totals"]["total_commits"] == 3
    assert "team_score" not in response["totals"]
