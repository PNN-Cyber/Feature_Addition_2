from __future__ import annotations

from typing import cast

from internship_activity_tracker.application import radar_service
from internship_activity_tracker.infrastructure.corpus.client import CorpusClient
from internship_activity_tracker.infrastructure.gitlab.client import GitLabClient


def test_build_gitlab_radar_normalizes_against_batch_maxima() -> None:
    metrics: dict[str, float] = {
        "commits": 5.0,
        "mrs_opened": 0.0,
        "mrs_merged": 2.0,
        "issues_opened": 1.0,
        "issues_closed": 0.0,
        "code_review_comments": 4.0,
    }
    max_values: dict[str, float] = {
        "commits": 10.0,
        "mrs_opened": 0.0,
        "mrs_merged": 4.0,
        "issues_opened": 2.0,
        "issues_closed": 0.0,
        "code_review_comments": 8.0,
    }

    result = radar_service.build_gitlab_radar("alice", "Alice", metrics, max_values=max_values)

    axes = {axis["axis"]: axis for axis in result["axes"]}
    assert axes["Commits"]["value"] == 50.0
    assert axes["Commits"]["raw_value"] == 5.0
    assert axes["MRs Opened"]["value"] == 0.0
    assert axes["Issues Closed"]["max_value"] == 0.0


def test_calculate_gitlab_metrics_uses_existing_gitlab_helpers(monkeypatch) -> None:
    monkeypatch.setattr(radar_service.users, "get_user_by_username", lambda client, username: {"id": 7})
    monkeypatch.setattr(
        radar_service.merge_requests,
        "get_user_mrs",
        lambda client, user_id, username=None, since=None, until=None, project_ids=None: (
            [
                {"role": "Authored", "user_notes_count": 9},
                {"role": "Assigned", "user_notes_count": 3},
                {"role": "Authored & Assigned", "user_notes_count": 2},
            ],
            {"opened": 4, "merged": 2},
        ),
    )
    monkeypatch.setattr(
        radar_service.issues,
        "get_user_issues",
        lambda client, user_id, username=None, since=None, until=None, project_ids=None: (
            [],
            {"opened": 6, "closed": 5},
        ),
    )
    monkeypatch.setattr(
        radar_service.batch_engine,
        "fetch_user_commits_only",
        lambda client, username, since=None, until=None, project_ids=None, cached_user_obj=None: {
            "commit_stats": {"total": 11}
        },
    )

    metrics = radar_service.calculate_gitlab_metrics(cast(GitLabClient, object()), "alice", project_ids=[101])

    assert metrics == {
        "commits": 11,
        "mrs_opened": 4,
        "mrs_merged": 2,
        "issues_opened": 6,
        "issues_closed": 5,
        "code_review_comments": 5,
    }


def test_calculate_gitlab_metrics_returns_zeroes_for_missing_user(monkeypatch) -> None:
    monkeypatch.setattr(radar_service.users, "get_user_by_username", lambda client, username: None)

    metrics = radar_service.calculate_gitlab_metrics(cast(GitLabClient, object()), "missing")

    assert metrics == {
        "commits": 0,
        "mrs_opened": 0,
        "mrs_merged": 0,
        "issues_opened": 0,
        "issues_closed": 0,
        "code_review_comments": 0,
    }


def test_calculate_corpus_metrics_counts_audio_validation_hours_and_languages() -> None:
    class DummyCorpusClient:
        def fetch_records(self, username, start_date=None, end_date=None):
            assert username == "alice_corpus"
            return [
                {
                    "id": "1",
                    "media_type": "audio",
                    "status": "validated",
                    "duration_seconds": 7200,
                    "language": "Telugu",
                },
                {
                    "id": "2",
                    "media_type": "text",
                    "reviewed": True,
                    "language": "Hindi",
                },
                {
                    "id": "3",
                    "media_type": "audio",
                    "language": "Telugu",
                },
            ]

        def extract_all_media(self, records):
            return {"audio": [records[0], records[2]], "text": [records[1]], "video": [], "file": []}

    metrics = radar_service.calculate_corpus_metrics(cast(CorpusClient, DummyCorpusClient()), "alice_corpus")

    assert metrics == {
        "audio_submitted": 2,
        "recordings_validated": 2,
        "hours_contributed": 2.0,
        "languages_covered": 2,
    }


def test_calculate_corpus_metrics_returns_zeroes_when_fetch_fails() -> None:
    class FailingCorpusClient:
        def fetch_records(self, username, start_date=None, end_date=None):
            raise RuntimeError("Corpus unavailable")

    metrics = radar_service.calculate_corpus_metrics(cast(CorpusClient, FailingCorpusClient()), "alice_corpus")

    assert metrics == {
        "audio_submitted": 0,
        "recordings_validated": 0,
        "hours_contributed": 0,
        "languages_covered": 0,
    }
