"""
Supervisor evaluation data-signal aggregation service.

Aggregates read-only informational signals from multiple platforms
(corpus.swecha.org, code.swecha.org, learning.swecha.org) that a mentor
can consult when rating an intern on the ``performs_dependably`` evaluation
parameter (issue #66).

CRITICAL — strict read-only contract
──────────────────────────────────────
These signals are NEVER used to auto-calculate or auto-set any rating.
They exist solely to inform human (mentor) judgment.  Any code that attempts
to derive a rating from these signals violates the spec and must be removed.

Integration notes
─────────────────
* corpus.swecha.org  — standup completion rate, approved-leave vs
  unexplained-absence ratio, faculty site-visit flags.
* code.swecha.org    — commit frequency consistency, pipeline success rate,
  on-time issue/MR closure rates.
* learning.swecha.org — course/module completion pace, on-time assignment
  submissions.  Integration point for issue #58 is marked with a stub
  comment block so it can be wired up once #58 is fully merged.
"""

from __future__ import annotations

import importlib
import logging
from typing import Any

from sqlalchemy.orm import Session

logger = logging.getLogger(__name__)

# ── internal helpers ──────────────────────────────────────────────────────────


def _safe_pct(numerator: int, denominator: int) -> float | None:
    """Return numerator/denominator as a percentage (0-100) or None if denominator is 0."""
    if denominator == 0:
        return None
    return round(100.0 * numerator / denominator, 1)


# ── corpus.swecha.org signals ─────────────────────────────────────────────────


def get_standup_completion_signals(
    corpus_username: str,
    db: Session,
    since: str | None = None,
    until: str | None = None,
    corpus_token: str | None = None,
) -> dict[str, Any]:
    """
    Aggregate standup completion rate signals from corpus.swecha.org.

    Uses ``application/standup_service.py`` data structures to compute the
    fraction of expected daily standup slots (4 per day) that were submitted
    across the internship period.

    Args:
        corpus_username: The intern's Corpus platform username.
        db: Active SQLAlchemy session (used to look up intern batch/date range).
        since: Optional ISO date string to start aggregation from.
        until: Optional ISO date string to end aggregation at.
        corpus_token: Corpus auth token for fetching audio records.

    Returns:
        A dict with keys:
          total_expected_slots  — total standup slots in the date range
          completed_slots       — slots with a submission (GOOD or DELAYED)
          completion_rate_pct   — percentage completed (None if no expected slots)
          good_slots            — slots submitted within the ideal window
          delayed_slots         — slots submitted after the ideal window
          missing_slots         — slots with no submission
          source                — "corpus.swecha.org"
    """
    # Attempt to pull real data from standup_service if a corpus_token is available.
    if corpus_token:
        try:
            from internship_activity_tracker.application.standup_service import (
                REQUIRED_STANDUP_COUNT,
                _build_slot_results,
                _trailing_date_keys,
            )
            from internship_activity_tracker.infrastructure.corpus.client import CorpusClient

            client = CorpusClient()
            client.token = corpus_token
            records = client.fetch_records(corpus_username, start_date=since, end_date=until)

            # Group records by date using the same logic as standup_service
            from datetime import datetime
            from zoneinfo import ZoneInfo

            IST = ZoneInfo("Asia/Kolkata")
            audio_by_date: dict[str, list[dict[str, Any]]] = {}
            for rec in records or []:
                raw_ts = rec.get("uploaded_at", "")
                try:
                    ts_str = raw_ts.strip().replace("Z", "+00:00")
                    ts = datetime.fromisoformat(ts_str).astimezone(IST)
                    date_key = ts.date().isoformat()
                except Exception:
                    continue
                audio_by_date.setdefault(date_key, []).append(rec)

            # Build date range
            if since and until:
                date_keys = _trailing_date_keys(until, (len(_trailing_date_keys(until, 90))))
                # Use only the keys within our window
                date_keys = [k for k in date_keys if (since is None or k >= since) and (until is None or k <= until)]
            elif audio_by_date:
                date_keys = sorted(audio_by_date.keys())
            else:
                date_keys = []

            good_total = delayed_total = missing_total = 0
            for dk in date_keys:
                slot_results = _build_slot_results(audio_by_date.get(dk, []), dk)
                for slot in slot_results:
                    s = slot.get("status", "MISSING")
                    if s == "GOOD":
                        good_total += 1
                    elif s == "DELAYED":
                        delayed_total += 1
                    else:
                        missing_total += 1

            total_expected = len(date_keys) * REQUIRED_STANDUP_COUNT
            completed = good_total + delayed_total
            return {
                "total_expected_slots": total_expected,
                "completed_slots": completed,
                "completion_rate_pct": _safe_pct(completed, total_expected),
                "good_slots": good_total,
                "delayed_slots": delayed_total,
                "missing_slots": missing_total,
                "source": "corpus.swecha.org",
            }
        except Exception as exc:
            logger.warning("Standup signal fetch failed for %s: %s", corpus_username, exc)

    # Fallback stub when corpus_token is unavailable or fetch fails.
    return {
        "total_expected_slots": None,
        "completed_slots": None,
        "completion_rate_pct": None,
        "good_slots": None,
        "delayed_slots": None,
        "missing_slots": None,
        "source": "corpus.swecha.org",
        "note": "Corpus token required to compute standup signals.",
    }


def get_leave_and_visit_signals(
    corpus_username: str,
    db: Session,
    corpus_token: str | None = None,
) -> dict[str, Any]:
    """
    Aggregate approved-leave vs. unexplained-absence ratio and faculty
    site-visit flags from corpus.swecha.org (HR/Admin data, issue #21 & #63).

    NOTE: Issues #21 (leave management) and #63 (faculty site-visit) may not
    be fully integrated yet.  This function returns a stub with a comment block
    indicating the integration point.

    Returns:
        A dict with keys:
          approved_leave_days      — days with approved leave recorded
          unexplained_absence_days — days marked absent without approved leave
          absence_ratio_pct        — unexplained_absence / (approved + unexplained) %
          faculty_visit_flags      — list of dates with faculty-flagged behaviour
          source                   — "corpus.swecha.org (HR/Admin)"
          integration_note         — details about pending integrations
    """
    # ── Integration point for issues #21 and #63 ─────────────────────────────
    # When the HR/Admin leave management API (issue #21) is available, replace
    # the stub below with a real call:
    #
    #   leave_records = hr_client.get_leave_records(corpus_username)
    #   approved = sum(1 for r in leave_records if r["status"] == "approved")
    #   unexplained = sum(1 for r in leave_records if r["status"] == "unexplained")
    #
    # When the faculty site-visit tracking (issue #63) is available:
    #   visit_flags = faculty_client.get_visit_flags(corpus_username)
    # ──────────────────────────────────────────────────────────────────────────
    return {
        "approved_leave_days": None,
        "unexplained_absence_days": None,
        "absence_ratio_pct": None,
        "faculty_visit_flags": [],
        "source": "corpus.swecha.org (HR/Admin)",
        "integration_note": (
            "Pending integration with issue #21 (leave management) and issue #63 (faculty site-visit tracking)."
        ),
    }


# ── code.swecha.org signals ───────────────────────────────────────────────────


def get_gitlab_dependability_signals(
    gitlab_username: str,
    gitlab_client: Any | None = None,
    since: str | None = None,
    until: str | None = None,
) -> dict[str, Any]:
    """
    Aggregate commit frequency consistency, pipeline success rate, and
    on-time issue/MR closure rates from code.swecha.org.

    Uses helpers from ``services/batch/compliance_checks.py`` where applicable.

    Args:
        gitlab_username: The intern's GitLab username.
        gitlab_client: An authenticated GitLabClient instance.  When None,
            stub data is returned so callers can still render the UI.
        since: ISO date lower bound for activity lookups.
        until: ISO date upper bound for activity lookups.

    Returns:
        A dict with keys:
          commit_days              — number of days with at least one commit
          total_days               — number of calendar days in the period
          commit_consistency_pct   — commit_days / total_days %
          longest_gap_days         — longest consecutive days without a commit
          pipeline_runs_total      — total CI pipeline runs
          pipeline_success_total   — successful pipeline runs
          pipeline_success_rate_pct — pipeline_success / pipeline_runs %
          issues_with_due_date     — issues that had a due date set
          issues_closed_on_time    — issues closed on or before due date
          mrs_with_due_date        — MRs that had a due date set
          mrs_closed_on_time       — MRs merged/closed on or before due date
          on_time_closure_rate_pct — combined on-time closure % across issues+MRs
          source                   — "code.swecha.org"
    """
    stub: dict[str, Any] = {
        "commit_days": None,
        "total_days": None,
        "commit_consistency_pct": None,
        "longest_gap_days": None,
        "pipeline_runs_total": None,
        "pipeline_success_total": None,
        "pipeline_success_rate_pct": None,
        "issues_with_due_date": None,
        "issues_closed_on_time": None,
        "mrs_with_due_date": None,
        "mrs_closed_on_time": None,
        "on_time_closure_rate_pct": None,
        "source": "code.swecha.org",
    }

    if gitlab_client is None:
        stub["note"] = "GitLab client required to compute code activity signals."
        return stub

    try:
        from datetime import date, timedelta

        compliance_service = importlib.import_module("internship_activity_tracker.application.compliance_service")

        # ── commit frequency consistency ──────────────────────────────────────
        commit_payload = compliance_service.get_user_commits(
            gitlab_client,
            username=gitlab_username,
            since=since,
            until=until,
        )
        commit_list = commit_payload.get("commits") or []
        if commit_list:
            commit_dates = sorted({c.get("committed_date", "")[:10] for c in commit_list if c.get("committed_date")})
            if since and until:
                start = date.fromisoformat(since)
                end = date.fromisoformat(until)
            elif commit_dates:
                start = date.fromisoformat(commit_dates[0])
                end = date.fromisoformat(commit_dates[-1])
            else:
                start = end = date.today()

            total_days = (end - start).days + 1
            commit_day_set = {date.fromisoformat(d) for d in commit_dates}
            commit_days = len(commit_day_set)

            # longest gap without commits
            longest_gap = 0
            if commit_dates:
                current = start
                gap = 0
                while current <= end:
                    if current in commit_day_set:
                        longest_gap = max(longest_gap, gap)
                        gap = 0
                    else:
                        gap += 1
                    current += timedelta(days=1)
                longest_gap = max(longest_gap, gap)

            stub.update(
                {
                    "commit_days": commit_days,
                    "total_days": total_days,
                    "commit_consistency_pct": _safe_pct(commit_days, total_days),
                    "longest_gap_days": longest_gap,
                }
            )

        # ── pipeline success rate ─────────────────────────────────────────────
        # Fetch user projects then aggregate pipeline results.
        # services/batch/compliance_checks.py helpers work per-project;
        # here we aggregate across all intern projects.
        try:
            _users = importlib.import_module("internship_activity_tracker.infrastructure.gitlab.users")

            user_info = _users.get_user_by_username(gitlab_client, gitlab_username)
            user_gl_id = user_info.get("id") if user_info else None
            projects = gitlab_client._get_paginated(
                f"/users/{user_gl_id}/projects" if user_gl_id else f"/users/{gitlab_username}/projects",
                params={"owned": True, "per_page": 50},
                all=True,
            )
            pipeline_total = pipeline_success = 0
            issues_due = issues_on_time = 0
            mrs_due = mrs_on_time = 0
            for proj in projects or []:
                pid = proj.get("id")
                if not pid:
                    continue
                # pipelines
                try:
                    pipes = gitlab_client._get_paginated(
                        f"/projects/{pid}/pipelines",
                        params={"username": gitlab_username, "per_page": 100},
                        all=True,
                    )
                    for p in pipes or []:
                        pipeline_total += 1
                        if p.get("status") == "success":
                            pipeline_success += 1
                except Exception:
                    pass
                # issues on-time closure
                try:
                    proj_issues = gitlab_client._get_paginated(
                        f"/projects/{pid}/issues",
                        params={"assignee_username": gitlab_username, "state": "closed", "per_page": 100},
                        all=True,
                    )
                    for issue in proj_issues or []:
                        due = issue.get("due_date")
                        closed_at = (issue.get("closed_at") or "")[:10]
                        if due:
                            issues_due += 1
                            if closed_at and closed_at <= due:
                                issues_on_time += 1
                except Exception:
                    pass
                # MR on-time closure
                try:
                    proj_mrs = gitlab_client._get_paginated(
                        f"/projects/{pid}/merge_requests",
                        params={"author_username": gitlab_username, "state": "merged", "per_page": 100},
                        all=True,
                    )
                    for mr in proj_mrs or []:
                        # MRs don't natively have due_date; use milestone due date if set
                        milestone = mr.get("milestone") or {}
                        due = milestone.get("due_date")
                        merged_at = (mr.get("merged_at") or "")[:10]
                        if due:
                            mrs_due += 1
                            if merged_at and merged_at <= due:
                                mrs_on_time += 1
                except Exception:
                    pass

            combined_due = issues_due + mrs_due
            combined_on_time = issues_on_time + mrs_on_time
            stub.update(
                {
                    "pipeline_runs_total": pipeline_total,
                    "pipeline_success_total": pipeline_success,
                    "pipeline_success_rate_pct": _safe_pct(pipeline_success, pipeline_total),
                    "issues_with_due_date": issues_due,
                    "issues_closed_on_time": issues_on_time,
                    "mrs_with_due_date": mrs_due,
                    "mrs_closed_on_time": mrs_on_time,
                    "on_time_closure_rate_pct": _safe_pct(combined_on_time, combined_due),
                }
            )
        except Exception as exc:
            logger.warning("Pipeline/closure signal fetch failed for %s: %s", gitlab_username, exc)

    except Exception as exc:
        logger.warning("GitLab dependability signal fetch failed for %s: %s", gitlab_username, exc)
        stub["note"] = f"Signal fetch error: {exc}"

    return stub


# ── learning.swecha.org signals ───────────────────────────────────────────────


def get_learning_signals(
    corpus_username: str,
    corpus_token: str | None = None,
) -> dict[str, Any]:
    """
    Aggregate course/module completion pace and on-time assignment submission
    signals from learning.swecha.org.

    ── Integration point for issue #58 ──────────────────────────────────────
    Issue #58 introduces the learning platform integration.  When that work
    is fully merged, replace the stub body below with:

        from internship_activity_tracker.services.learning import learning_client
        progress = learning_client.get_intern_progress(corpus_username, token=corpus_token)
        return {
            "modules_completed": progress["completed"],
            "modules_total":     progress["total"],
            "completion_pace_pct": _safe_pct(progress["completed"], progress["total"]),
            "assignments_submitted_on_time": progress["on_time_submissions"],
            "assignments_total":  progress["total_assignments"],
            "on_time_submission_rate_pct": _safe_pct(
                progress["on_time_submissions"], progress["total_assignments"]
            ),
            "source": "learning.swecha.org",
        }
    ─────────────────────────────────────────────────────────────────────────

    Returns:
        A stub dict with None values and an integration_note until #58 lands.
    """
    # ── STUB — replace when issue #58 is integrated ──────────────────────────
    return {
        "modules_completed": None,
        "modules_total": None,
        "completion_pace_pct": None,
        "assignments_submitted_on_time": None,
        "assignments_total": None,
        "on_time_submission_rate_pct": None,
        "source": "learning.swecha.org",
        "integration_note": "Pending integration with issue #58 (learning platform).",
    }


# ── aggregated entry point ────────────────────────────────────────────────────


def get_performs_dependably_signals(
    intern_corpus_username: str,
    intern_gitlab_username: str | None,
    db: Session,
    corpus_token: str | None = None,
    gitlab_client: Any | None = None,
    since: str | None = None,
    until: str | None = None,
) -> dict[str, Any]:
    """
    Aggregate all data signals relevant to the ``performs_dependably``
    evaluation parameter for a specific intern.

    This is the primary entry point called by the API router.  It collects
    signals from all three platforms and returns them in a single dict that
    is surfaced read-only alongside the rating form.

    STRICT READ-ONLY CONTRACT: the returned signals MUST NOT be used to
    auto-calculate or auto-set the rating.  They are purely informational.

    Args:
        intern_corpus_username: The intern's Corpus username.
        intern_gitlab_username: The intern's GitLab username (may be None).
        db: SQLAlchemy session.
        corpus_token: Corpus auth token for fetching standup/HR data.
        gitlab_client: Authenticated GitLabClient instance.
        since: Optional ISO date lower bound.
        until: Optional ISO date upper bound.

    Returns:
        A dict with top-level keys ``standup``, ``leave_and_visits``,
        ``gitlab``, and ``learning``, each containing the signals from
        the respective platform.  Also includes a ``parameter_key`` field
        confirming which evaluation parameter these signals belong to.
    """
    standup_signals = get_standup_completion_signals(
        corpus_username=intern_corpus_username,
        db=db,
        since=since,
        until=until,
        corpus_token=corpus_token,
    )
    leave_signals = get_leave_and_visit_signals(
        corpus_username=intern_corpus_username,
        db=db,
        corpus_token=corpus_token,
    )
    gitlab_signals = get_gitlab_dependability_signals(
        gitlab_username=intern_gitlab_username or "",
        gitlab_client=gitlab_client if intern_gitlab_username else None,
        since=since,
        until=until,
    )
    learning_signals = get_learning_signals(
        corpus_username=intern_corpus_username,
        corpus_token=corpus_token,
    )

    return {
        "parameter_key": "performs_dependably",
        "parameter_label": "Performs in a dependable manner",
        "read_only": True,  # explicit contract: these signals must not influence the rating programmatically
        "standup": standup_signals,
        "leave_and_visits": leave_signals,
        "gitlab": gitlab_signals,
        "learning": learning_signals,
    }
