from types import SimpleNamespace

from sqlalchemy import create_engine, text
from sqlalchemy.orm import sessionmaker

from internship_activity_tracker.application import leaderboard_service
from internship_activity_tracker.infrastructure.database import Base


def _session():
    engine = create_engine("sqlite:///:memory:")
    Base.metadata.create_all(engine)
    factory = sessionmaker(bind=engine, expire_on_commit=False)
    db = factory()
    return engine, db


def test_analyze_teams_includes_member_and_team_reciprocity(monkeypatch):
    engine, session = _session()
    try:
        session.execute(
            text(
                """
                CREATE TABLE review_reciprocity_stats (
                    gitlab_username VARCHAR NOT NULL,
                    reciprocity_ratio FLOAT NOT NULL
                )
                """
            )
        )
        session.execute(
            text(
                """
                INSERT INTO review_reciprocity_stats (gitlab_username, reciprocity_ratio)
                VALUES ('alice_gl', 0.75), ('bob_gl', 0.5)
                """
            )
        )
        session.commit()

        def fake_process_batch_users(client, usernames, **kwargs):
            return [
                {
                    "username": username,
                    "status": "Success",
                    "data": {
                        "commit_stats": {"total": 1},
                        "mr_stats": {"total": 1, "merged": 0},
                        "issue_stats": {"closed": 0},
                    },
                }
                for username in usernames
            ]

        monkeypatch.setattr(leaderboard_service.batch_engine, "process_batch_users", fake_process_batch_users)
        team = SimpleNamespace(
            team_name="Team Alpha",
            project_name="",
            members=[SimpleNamespace(username="alice_gl"), SimpleNamespace(username="bob_gl")],
        )

        result = leaderboard_service.analyze_teams(
            session, object(), [team], since=None, until=None, allowed_usernames=None
        )

        ratios = {member["username"]: member["reciprocity_ratio"] for member in result[0]["members"]}
        assert ratios == {"alice_gl": 0.75, "bob_gl": 0.5}
        assert result[0]["totals"]["reciprocity_ratio"] == 0.625
    finally:
        session.close()
        Base.metadata.drop_all(engine)
        engine.dispose()


def test_analyze_teams_handles_missing_reciprocity_table(monkeypatch):
    engine, session = _session()
    try:
        monkeypatch.setattr(
            leaderboard_service.batch_engine,
            "process_batch_users",
            lambda client, usernames, **kwargs: [{"username": usernames[0], "status": "Success", "data": {}}],
        )
        team = SimpleNamespace(team_name="Team Alpha", project_name="", members=[SimpleNamespace(username="alice_gl")])

        result = leaderboard_service.analyze_teams(
            session, object(), [team], since=None, until=None, allowed_usernames=None
        )

        assert result[0]["members"][0]["reciprocity_ratio"] is None
        assert result[0]["totals"]["reciprocity_ratio"] is None
    finally:
        session.close()
        Base.metadata.drop_all(engine)
        engine.dispose()
