from __future__ import annotations

from typing import Any

from internship_activity_tracker.infrastructure.corpus.client import CorpusClient
from internship_activity_tracker.infrastructure.gitlab import batch as batch_engine
from internship_activity_tracker.infrastructure.gitlab import issues, merge_requests, users
from internship_activity_tracker.infrastructure.gitlab.client import GitLabClient

GITLAB_AXES = [
    ("Commits", "commits"),
    ("MRs Opened", "mrs_opened"),
    ("MRs Merged", "mrs_merged"),
    ("Issues Opened", "issues_opened"),
    ("Issues Closed", "issues_closed"),
    ("Code Review Comments", "code_review_comments"),
]

CORPUS_AXES = [
    ("Audio Recordings Submitted", "audio_submitted"),
    ("Recordings Validated", "recordings_validated"),
    ("Hours Contributed", "hours_contributed"),
    ("Languages Covered", "languages_covered"),
]


def _empty_metrics(axes: list[tuple[str, str]]) -> dict[str, float]:
    return {axis_key: 0 for _axis_label, axis_key in axes}


def _build_axes(
    metrics: dict[str, float],
    axes: list[tuple[str, str]],
    max_values: dict[str, float] | None = None,
) -> list[dict[str, float | str]]:
    if max_values is None:
        max_values = {axis_key: max(float(metrics.get(axis_key, 0)), 1.0) for _label, axis_key in axes}

    result: list[dict[str, float | str]] = []
    for axis_label, axis_key in axes:
        raw_value = float(metrics.get(axis_key, 0))
        max_value = float(max_values.get(axis_key, 0))
        normalized = round((raw_value / max_value) * 100, 1) if max_value > 0 else 0.0
        result.append(
            {
                "axis": axis_label,
                "value": normalized,
                "raw_value": raw_value,
                "max_value": max_value,
            }
        )
    return result


def calculate_gitlab_metrics(
    client: GitLabClient,
    username: str,
    since: str | None = None,
    until: str | None = None,
    project_ids: list[int] | None = None,
) -> dict[str, float]:
    """Calculate raw GitLab metrics for radar chart axes."""
    user_obj = users.get_user_by_username(client, username)
    if not user_obj:
        return _empty_metrics(GITLAB_AXES)

    user_id = user_obj.get("id")
    if not user_id:
        return _empty_metrics(GITLAB_AXES)

    mrs, mr_stats = merge_requests.get_user_mrs(
        client, user_id, username=username, since=since, until=until, project_ids=project_ids
    )
    _issues_list, issue_stats = issues.get_user_issues(
        client, user_id, username=username, since=since, until=until, project_ids=project_ids
    )
    commit_payload = batch_engine.fetch_user_commits_only(
        client, username, since=since, until=until, project_ids=project_ids, cached_user_obj=user_obj
    )
    commit_payload = commit_payload or {}
    commit_stats = commit_payload.get("commit_stats") or {}

    # Count code review comments (user_notes_count on MRs where user is not author)
    code_review_comments = 0
    for mr in mrs:
        if mr.get("role") in ("Assigned", "Authored & Assigned"):
            # User is reviewer on this MR
            code_review_comments += mr.get("user_notes_count", 0)

    return {
        "commits": commit_stats.get("total", len(commit_payload.get("commits") or [])),
        "mrs_opened": mr_stats.get("opened", 0),
        "mrs_merged": mr_stats.get("merged", 0),
        "issues_opened": issue_stats.get("opened", 0),
        "issues_closed": issue_stats.get("closed", 0),
        "code_review_comments": code_review_comments,
    }


def _extract_text_values(value: Any, depth: int = 0) -> list[str]:
    if depth > 5 or value is None:
        return []
    if isinstance(value, str):
        return [value.strip()] if value.strip() else []
    if isinstance(value, (int, float)):
        return [str(value)]
    if isinstance(value, list):
        values: list[str] = []
        for item in value:
            values.extend(_extract_text_values(item, depth + 1))
        return values
    if isinstance(value, dict):
        values: list[str] = []
        for key in ("language", "name", "slug", "title", "value", "label"):
            values.extend(_extract_text_values(value.get(key), depth + 1))
        return values
    return []


def _duration_hours(record: dict[str, Any]) -> float:
    for key in ("duration_seconds", "duration", "audio_duration", "length_seconds"):
        value = record.get(key)
        if isinstance(value, (int, float)) and value > 0:
            return float(value) / 3600
        if isinstance(value, str):
            try:
                parsed = float(value)
            except ValueError:
                continue
            if parsed > 0:
                return parsed / 3600
    return 0.0


def _is_validated_record(record: dict[str, Any]) -> bool:
    status = str(record.get("status") or record.get("review_status") or record.get("validation_status") or "").lower()
    if status in {"validated", "approved", "reviewed", "accepted"}:
        return True
    for key in ("is_validated", "validated", "reviewed", "approved"):
        if record.get(key) is True:
            return True
    return False


def calculate_corpus_metrics(
    corpus_client: CorpusClient,
    corpus_username: str,
    since: str | None = None,
    until: str | None = None,
) -> dict[str, float]:
    """Calculate raw Corpus metrics for radar chart axes."""
    try:
        records = corpus_client.fetch_records(corpus_username, start_date=since, end_date=until)
    except Exception:
        return _empty_metrics(CORPUS_AXES)

    buckets = corpus_client.extract_all_media(records)

    audio_submitted = len(buckets.get("audio", []))
    recordings_validated = sum(1 for record in records if isinstance(record, dict) and _is_validated_record(record))
    hours_contributed = sum(_duration_hours(record) for record in records if isinstance(record, dict))
    if hours_contributed == 0 and audio_submitted:
        # Corpus records often omit duration; keep the axis useful with a conservative proxy.
        hours_contributed = float(audio_submitted)

    languages: set[str] = set()
    language_keys = ("language", "languages", "locale", "record_language")
    for record in records:
        if not isinstance(record, dict):
            continue
        for key in language_keys:
            for value in _extract_text_values(record.get(key)):
                candidate = value.strip().lower()
                if candidate and len(candidate) <= 40:
                    languages.add(candidate)
    languages_covered = len(languages)

    return {
        "audio_submitted": audio_submitted,
        "recordings_validated": recordings_validated,
        "hours_contributed": hours_contributed,
        "languages_covered": languages_covered,
    }


def build_gitlab_radar(
    username: str,
    display_name: str,
    metrics: dict[str, float],
    *,
    since: str | None = None,
    until: str | None = None,
    max_values: dict[str, float] | None = None,
) -> dict[str, Any]:
    return {
        "username": username,
        "display_name": display_name,
        "axes": _build_axes(metrics, GITLAB_AXES, max_values),
        "date_range": {"since": since, "until": until},
    }


def build_corpus_radar(
    corpus_username: str,
    display_name: str,
    metrics: dict[str, float],
    *,
    since: str | None = None,
    until: str | None = None,
    max_values: dict[str, float] | None = None,
) -> dict[str, Any]:
    return {
        "corpus_username": corpus_username,
        "display_name": display_name,
        "axes": _build_axes(metrics, CORPUS_AXES, max_values),
        "date_range": {"since": since, "until": until},
    }


def max_values_for(metrics_by_user: dict[str, dict[str, float]], axes: list[tuple[str, str]]) -> dict[str, float]:
    return {
        axis_key: max((float(metrics.get(axis_key, 0)) for metrics in metrics_by_user.values()), default=0.0)
        for _axis_label, axis_key in axes
    }
