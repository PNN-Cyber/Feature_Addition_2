from fastapi.testclient import TestClient

from app.dependencies import get_optional_gitlab_client
from app.main import app
from internship_activity_tracker.application import hackathon_service

client = TestClient(app)


class DummyClient:
    pass


def test_hackathon_contribution_endpoint_calculates_percentages(monkeypatch):
    def fake_process_batch_users(client, usernames, since=None, until=None, overrides=None):
        return [
            {
                "username": "alice",
                "status": "Success",
                "data": {
                    "commit_stats": {"total": 14},
                    "mr_stats": {"total": 3, "merged": 1},
                    "issue_stats": {"total": 5, "closed": 2},
                },
            },
            {
                "username": "bob",
                "status": "Success",
                "data": {
                    "commit_stats": {"total": 8},
                    "mr_stats": {"total": 2, "merged": 1},
                    "issue_stats": {"total": 2, "closed": 1},
                },
            },
            {
                "username": "carol",
                "status": "Success",
                "data": {
                    "commit_stats": {"total": 4},
                    "mr_stats": {"total": 1, "merged": 0},
                    "issue_stats": {"total": 1, "closed": 0},
                },
            },
        ]

    monkeypatch.setattr(hackathon_service.batch_engine, "process_batch_users", fake_process_batch_users)
    app.dependency_overrides[get_optional_gitlab_client] = lambda: DummyClient()

    try:
        response = client.get(
            "/api/hackathons/1/projects/7/contributions?team_members=alice,bob,carol&project_path=group/repo&start_date=2024-01-01&end_date=2024-01-31"
        )
    finally:
        app.dependency_overrides.clear()

    assert response.status_code == 200
    assert response.json() == {
        "hackathon_id": 1,
        "project_id": 7,
        "project_path": "group/repo",
        "start_date": "2024-01-01",
        "end_date": "2024-01-31",
        "members": [
            {
                "username": "alice",
                "commits": 14,
                "mrs": 3,
                "issues": 5,
                "raw_score": 22.0,
                "percentage": 55.0,
            },
            {
                "username": "bob",
                "commits": 8,
                "mrs": 2,
                "issues": 2,
                "raw_score": 12.0,
                "percentage": 30.0,
            },
            {
                "username": "carol",
                "commits": 4,
                "mrs": 1,
                "issues": 1,
                "raw_score": 6.0,
                "percentage": 15.0,
            },
        ],
    }
