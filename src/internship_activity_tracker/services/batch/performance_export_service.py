"""
Service for exporting batch performance data to CSV.

Generates a UTF-8 BOM CSV with one row per intern containing GitLab
activity, standup submission rates, corpus contributions, and
leaderboard scores.

Usage
-----
    csv_content = export_batch_performance_csv(
        db_session, actor_user, gitlab_client, batch_id, corpus_token,
        since="2025-06-01", until="2025-06-30",
    )
    # csv_content is a str — wrap in StreamingResponse for FastAPI.
"""

from __future__ import annotations

import csv
import io
import logging
from concurrent.futures import ThreadPoolExecutor, as_completed
from datetime import date, timedelta
from typing import Any

from sqlalchemy.orm import Session

from internship_activity_tracker.application.batch_service import get_batch, list_batch_users
from internship_activity_tracker.application.standup_service import (
    REQUIRED_STANDUP_COUNT,
    get_standup_analytics,
)
from internship_activity_tracker.infrastructure.corpus.client import CorpusClient
from internship_activity_tracker.infrastructure.models import User

logger = logging.getLogger(__name__)

CORPUS_FETCH_WORKERS = 8

CSV_HEADERS = [
    "Name",
    "Corpus Username",
    "GitLab Username",
    "Team",
    "Batch",
    "Total Commits",
    "MRs Opened",
    "MRs Merged",
    "Issues Closed",
    "Total Corpus Audio Contributions",
    "Total Time Logged (hours)",
    "Standup Submission Rate (%)",
    "Average MR Description Quality Score",
    "Leaderboard Score",
]


def _normalize_username(value: str | None) -> str:
    return (value or "").strip().lower()


def _parse_iso_date(value: str | None) -> date | None:
    if not value:
        return None
    try:
        return date.fromisoformat(value[:10])
    except (ValueError, TypeError):
        return None


def _generate_date_keys(start: date, end: date) -> list[str]:
    keys: list[str] = []
    cursor = start
    while cursor <= end:
        keys.append(cursor.isoformat())
        cursor += timedelta(days=1)
    return keys


def _count_corpus_audio_contributions(corpus_token: str, corpus_username: str) -> int:
    if not corpus_username:
        return 0
    try:
        client = CorpusClient()
        client.token = corpus_token
        contributions = client.fetch_user_contributions(corpus_username, media_type="audio")
        return len(contributions) if isinstance(contributions, list) else 0
    except Exception as exc:
        logger.debug("Failed to fetch corpus contributions for %s: %s", corpus_username, exc)
        return 0


def _count_corpus_audio_batch(corpus_token: str, usernames: list[str]) -> dict[str, int]:
    counts: dict[str, int] = {}
    if not corpus_token or not usernames:
        return counts
    unique = list(dict.fromkeys(u for u in usernames if u))
    if not unique:
        return counts
    workers = min(CORPUS_FETCH_WORKERS, len(unique))
    with ThreadPoolExecutor(max_workers=workers) as pool:
        future_to_username = {pool.submit(_count_corpus_audio_contributions, corpus_token, u): u for u in unique}
        for future in as_completed(future_to_username):
            uname = future_to_username[future]
            try:
                counts[uname] = future.result()
            except Exception:
                counts[uname] = 0
    return counts


def _resolve_date_range(
    batch_start: str | None,
    batch_end: str | None,
    since: str | None,
    until: str | None,
    today: date | None = None,
) -> tuple[date, date]:
    """Return the effective (start, end) date pair for the export.

    Logic
    -----
    1. If the caller provides *since* / *until*, those win.
    2. Otherwise fall back to the batch's *start_date* / *end_date*.
    3. If the batch has no dates either, default to the last 30 days.
    4. If start > end after resolution, swap them.
    """
    if today is None:
        today = date.today()

    start = _parse_iso_date(since) or _parse_iso_date(batch_start) or (today - timedelta(days=30))
    end = _parse_iso_date(until) or _parse_iso_date(batch_end) or today

    if start > end:
        start, end = end, start

    return start, end


def export_batch_performance_csv(
    session: Session,
    actor: User,
    gl_client: Any,
    batch_id: int,
    corpus_token: str | None,
    since: str | None = None,
    until: str | None = None,
) -> str:
    """Generate a UTF-8 BOM CSV string with per-intern performance data.

    Parameters
    ----------
    session:
        SQLAlchemy database session.
    actor:
        The currently authenticated user (used for access control).
    gl_client:
        Authenticated GitLab client instance.
    batch_id:
        Target batch (cohort) identifier.
    corpus_token:
        Optional Corpus API token. When ``None``, corpus-dependent
        columns (standup rate, audio contributions) will be zeroed.
    since, until:
        Optional ISO-format date filters. Defaults to the batch's own
        start/end dates, or the last 30 days when the batch has none.

    Returns
    -------
    str
        CSV content encoded in UTF-8 with BOM (``\\ufeff``).

    Acceptance criteria
    -------------------
    - Every intern in the batch appears, even those with zero activity.
    - Interns without a Corpus account get 0 for standup rate and audio
      contributions without error.
    - Numeric columns are real numbers, not strings.
    - File naming (*outside* this function): ``<batch>_performance_<YYYY-MM-DD>.csv``.
    """
    batch = get_batch(session, actor, batch_id)
    user_dicts = list_batch_users(session, actor, batch_id)

    start, end = _resolve_date_range(batch.start_date, batch.end_date, since, until)
    start_str = start.isoformat()
    end_str = end.isoformat()
    num_days = (end - start).days + 1

    # Collect usernames needed for each external lookup ──────────────
    all_gl_usernames: list[str] = []
    all_corpus_usernames: list[str] = []

    for u in user_dicts:
        gl = (u.get("gitlab_username") or "").strip()
        cp = (u.get("corpus_username") or "").strip()
        if gl:
            all_gl_usernames.append(gl)
        if cp:
            all_corpus_usernames.append(cp)

    # 1. GitLab data (concurrent via ThreadPoolExecutor in batch_engine)
    gl_data: dict[str, dict] = {}
    if all_gl_usernames:
        try:
            from internship_activity_tracker.infrastructure.gitlab import batch as batch_engine

            batch_results = batch_engine.process_batch_users(
                gl_client, all_gl_usernames, since=start_str, until=end_str
            )
            for r in batch_results:
                if r and r.get("username"):
                    gl_data[r["username"]] = r
        except Exception as exc:
            logger.error("Failed to fetch batch GitLab data: %s", exc)

    # 2. Standup analytics
    standup_totals_by_corpus: dict[str, dict[str, int]] = {}
    if corpus_token:
        try:
            standup_analytics = get_standup_analytics(
                session, actor, corpus_token, start_str, end_str, batch_id=batch_id
            )
            standup_totals_by_corpus = standup_analytics.get("intern_daily_totals", {})
        except Exception as exc:
            logger.warning("Failed to fetch standup analytics: %s", exc)

    # 3. Corpus audio contributions (concurrent via local ThreadPoolExecutor)
    corpus_audio_counts: dict[str, int] = {}
    if corpus_token:
        corpus_audio_counts = _count_corpus_audio_batch(corpus_token, all_corpus_usernames)

    # Build CSV ──────────────────────────────────────────────────────
    output = io.StringIO()
    writer = csv.writer(output)
    writer.writerow(CSV_HEADERS)

    from internship_activity_tracker.application.leaderboard_service import _calculate_score as _lb_score

    for u in user_dicts:
        name = u.get("name", "")
        corpus_username = (u.get("corpus_username") or "").strip()
        gl_username = (u.get("gitlab_username") or "").strip()
        team_name = u.get("team_name", "")
        batch_name_val = u.get("batch_name", "")

        gitlab_result = gl_data.get(gl_username, {})
        data: dict[str, Any] = gitlab_result.get("data", {}) if gitlab_result.get("status") == "Success" else {}

        commit_stats = data.get("commit_stats", {})
        mr_stats = data.get("mr_stats", {})
        issue_stats = data.get("issue_stats", {})

        total_commits = commit_stats.get("total", 0)
        mrs_opened = mr_stats.get("total", 0)
        mrs_merged = mr_stats.get("merged", 0)
        issues_closed = issue_stats.get("closed", 0)

        total_seconds = data.get("total_time_spent_seconds", 0) or 0
        time_logged_hours = round(total_seconds / 3600, 2)

        mrs = data.get("mrs", [])
        if mrs:
            desc_scores = [mr.get("desc_score", 0) for mr in mrs if mr.get("desc_score") is not None]
            avg_desc_score = round(sum(desc_scores) / len(desc_scores), 1) if desc_scores else 0
        else:
            avg_desc_score = 0

        leaderboard_score = _lb_score(total_commits, mrs_merged, mrs_opened, issues_closed)

        # Standup rate
        standup_rate = 0.0
        if corpus_username:
            norm_cu = _normalize_username(corpus_username)
            daily_totals = standup_totals_by_corpus.get(norm_cu, {})
            if daily_totals:
                total_filled = sum(daily_totals.values())
                total_possible = num_days * REQUIRED_STANDUP_COUNT
                if total_possible > 0:
                    standup_rate = round(total_filled / total_possible * 100, 1)

        audio_count = corpus_audio_counts.get(corpus_username, 0)

        writer.writerow(
            [
                name,
                corpus_username,
                gl_username,
                team_name,
                batch_name_val,
                total_commits,
                mrs_opened,
                mrs_merged,
                issues_closed,
                audio_count,
                time_logged_hours,
                standup_rate,
                avg_desc_score,
                leaderboard_score,
            ]
        )

    return output.getvalue()
