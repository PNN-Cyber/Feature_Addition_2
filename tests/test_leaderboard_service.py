import pytest
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

from internship_activity_tracker.application import leaderboard_service
from internship_activity_tracker.infrastructure.database import Base
from internship_activity_tracker.infrastructure.models import User


@pytest.fixture()
def session():
    engine = create_engine("sqlite:///:memory:")
    Base.metadata.create_all(engine)
    factory = sessionmaker(bind=engine, expire_on_commit=False)
    db = factory()
    yield db
    db.close()
    Base.metadata.drop_all(engine)
    engine.dispose()


def _user(
    name: str,
    corpus_username: str,
    *,
    institution_id: str,
    gitlab_username: str | None,
    role: str = "intern",
    institution_name: str = "Swecha College",
    global_email: str | None = None,
    global_username: str | None = None,
) -> User:
    return User(
        name=name,
        corpus_username=corpus_username,
        institution_id=institution_id,
        institution_name=institution_name,
        gitlab_username=gitlab_username,
        role=role,
        global_email=global_email,
        global_username=global_username,
    )


def test_analyze_institution_members_ranks_interns_by_score(session, monkeypatch):
    session.add_all(
        [
            _user("Alice", "alice", institution_id="INST1", gitlab_username="alice_gl"),
            _user(
                "Bob",
                "bob",
                institution_id="INST1",
                gitlab_username="bob_gl",
                global_email="bob@example.com",
                global_username="bob_global",
            ),
            _user("Mentor", "mentor", institution_id="INST1", gitlab_username="mentor_gl", role="mentor"),
            _user("Chandra", "chandra", institution_id="INST2", gitlab_username="chandra_gl"),
            _user("No GitLab", "nogitlab", institution_id="INST1", gitlab_username=None),
        ]
    )
    session.flush()

    captured = {}

    def fake_process_batch_users(client, usernames, *, since, until, overrides):
        captured["client"] = client
        captured["usernames"] = usernames
        captured["since"] = since
        captured["until"] = until
        captured["overrides"] = overrides
        return [
            {
                "username": "alice_gl",
                "status": "Success",
                "data": {
                    "commit_stats": {"total": 2},
                    "mr_stats": {"total": 1, "merged": 0},
                    "issue_stats": {"closed": 0},
                },
            },
            {
                "username": "bob_gl",
                "status": "Success",
                "data": {
                    "commit_stats": {"total": 3},
                    "mr_stats": {"total": 2, "merged": 1},
                    "issue_stats": {"closed": 1},
                    "groups": ["g1"],
                },
            },
        ]

    monkeypatch.setattr(leaderboard_service.batch_engine, "process_batch_users", fake_process_batch_users)

    result = leaderboard_service.analyze_institution_members(
        session,
        client=object(),
        institution_id="INST1",
        since="2026-07-01T00:00:00Z",
        until="2026-07-07T23:59:59Z",
    )

    assert result["institution_id"] == "INST1"
    assert result["institution_name"] == "Swecha College"
    assert [member["username"] for member in result["members"]] == ["bob_gl", "alice_gl"]
    assert [member["score"] for member in result["members"]] == [15, 4]
    assert captured["usernames"] == ["alice_gl", "bob_gl"]
    assert captured["since"] == "2026-07-01T00:00:00Z"
    assert captured["until"] == "2026-07-07T23:59:59Z"
    assert captured["overrides"] == {
        "bob_gl": {
            "override_email": "bob@example.com",
            "override_username": "bob_global",
        }
    }


def test_analyze_institution_members_returns_empty_list_without_gitlab_users(session, monkeypatch):
    session.add(_user("Alice", "alice", institution_id="INST1", gitlab_username=None))
    session.flush()

    def fail_if_called(*args, **kwargs):
        raise AssertionError("GitLab should not be called when no institution members have GitLab usernames.")

    monkeypatch.setattr(leaderboard_service.batch_engine, "process_batch_users", fail_if_called)

    result = leaderboard_service.analyze_institution_members(
        session,
        client=object(),
        institution_id="INST1",
        since=None,
        until=None,
    )

    assert result == {
        "institution_id": "INST1",
        "institution_name": None,
        "members": [],
    }
