"""
Supervisor Evaluation Service — Issue #72.

Business rules
──────────────
• Only a mentor can create or update an evaluation.
• Interns, faculty (incharge), and admins have read-only access.
• A mentor produces exactly one evaluation per intern per batch
  (upsert semantics — calling submit again updates existing ratings).
• parameter_key must be a registered key in VALID_PARAMETER_KEYS.
• rating must be a value in VALID_RATINGS.
• Supporting signals are advisory only — never auto-populate ratings.
"""

from __future__ import annotations

import logging
from datetime import datetime, timezone
from typing import Any

from sqlalchemy import select
from sqlalchemy.orm import Session, selectinload

from internship_activity_tracker.application.evaluation_constants import (
    EVALUATION_PARAMETERS,
    VALID_PARAMETER_KEYS,
    VALID_RATINGS,
)
from internship_activity_tracker.application.exceptions import AppError, ForbiddenError, NotFoundError
from internship_activity_tracker.infrastructure.models import (
    Batch,
    SupervisorEvaluation,
    SupervisorEvaluationRating,
    User,
)

logger = logging.getLogger(__name__)

# ── Permissions ───────────────────────────────────────────────────────────────

_READ_ROLES = frozenset({"intern", "mentor", "admin", "incharge"})
_WRITE_ROLES = frozenset({"mentor"})


def _require_write(actor: User) -> None:
    if actor.role not in _WRITE_ROLES:
        raise ForbiddenError("Only mentors can submit or update evaluations.")


def _require_read(actor: User) -> None:
    if actor.role not in _READ_ROLES:
        raise ForbiddenError("You are not authorised to view evaluations.")


# ── Helpers ───────────────────────────────────────────────────────────────────


def _validate_parameter_key(key: str) -> None:
    if key not in VALID_PARAMETER_KEYS:
        valid = ", ".join(sorted(VALID_PARAMETER_KEYS))
        raise AppError(
            f"Invalid parameter_key '{key}'. Valid values: {valid}.",
            status_code=422,
        )


def _validate_rating(rating: str) -> None:
    if rating not in VALID_RATINGS:
        valid = ", ".join(sorted(VALID_RATINGS))
        raise AppError(
            f"Invalid rating '{rating}'. Valid values: {valid}.",
            status_code=422,
        )


def _load_evaluation(session: Session, intern_id: int, mentor_id: int, batch_id: int) -> SupervisorEvaluation | None:
    return session.scalars(
        select(SupervisorEvaluation)
        .where(
            SupervisorEvaluation.intern_id == intern_id,
            SupervisorEvaluation.mentor_id == mentor_id,
            SupervisorEvaluation.batch_id == batch_id,
        )
        .options(selectinload(SupervisorEvaluation.ratings))
    ).first()


def _evaluation_to_dict(evaluation: SupervisorEvaluation) -> dict[str, Any]:
    ratings_out: list[dict[str, Any]] = []
    for r in evaluation.ratings:
        param_meta = EVALUATION_PARAMETERS.get(r.parameter_key, {})
        ratings_out.append(
            {
                "parameter_key": r.parameter_key,
                "label": param_meta.get("label", r.parameter_key),
                "description": param_meta.get("description", ""),
                "rating": r.rating,
            }
        )

    return {
        "id": evaluation.id,
        "intern_id": evaluation.intern_id,
        "mentor_id": evaluation.mentor_id,
        "batch_id": evaluation.batch_id,
        "submitted_at": evaluation.submitted_at.isoformat() if evaluation.submitted_at else None,
        "ratings": ratings_out,
    }


# ── Public API ────────────────────────────────────────────────────────────────


def submit_evaluation(
    session: Session,
    actor: User,
    intern_id: int,
    batch_id: int,
    ratings: list[dict[str, str]],
) -> dict[str, Any]:
    """Create or update a supervisor evaluation (mentor only).

    ``ratings`` is a list of dicts with ``parameter_key`` and ``rating`` keys.
    Upsert semantics — calling again updates existing rating rows.
    """
    _require_write(actor)

    # Validate all inputs before touching the DB
    for entry in ratings:
        _validate_parameter_key(entry["parameter_key"])
        _validate_rating(entry["rating"])

    # Confirm intern exists
    intern = session.get(User, intern_id)
    if intern is None:
        raise NotFoundError(f"Intern with id={intern_id} not found.")

    # Confirm batch exists
    batch = session.get(Batch, batch_id)
    if batch is None:
        raise NotFoundError(f"Batch with id={batch_id} not found.")

    now = datetime.now(tz=timezone.utc)

    evaluation = _load_evaluation(session, intern_id, actor.id, batch_id)

    if evaluation is None:
        evaluation = SupervisorEvaluation(
            intern_id=intern_id,
            mentor_id=actor.id,
            batch_id=batch_id,
            submitted_at=now,
        )
        session.add(evaluation)
        session.flush()
        logger.info(
            "Created supervisor evaluation id=%s mentor=%s intern=%s batch=%s",
            evaluation.id,
            actor.id,
            intern_id,
            batch_id,
        )
    else:
        evaluation.submitted_at = now

    # Upsert individual rating rows
    existing: dict[str, SupervisorEvaluationRating] = {r.parameter_key: r for r in evaluation.ratings}
    for entry in ratings:
        key = entry["parameter_key"]
        if key in existing:
            existing[key].rating = entry["rating"]
        else:
            new_row = SupervisorEvaluationRating(
                evaluation_id=evaluation.id,
                parameter_key=key,
                rating=entry["rating"],
            )
            session.add(new_row)

    session.commit()
    session.refresh(evaluation)

    return _evaluation_to_dict(evaluation)


def get_evaluation(
    session: Session,
    actor: User,
    intern_id: int,
    mentor_id: int,
    batch_id: int,
) -> dict[str, Any]:
    """Return a specific mentor's evaluation for an intern (read-only for non-mentors)."""
    _require_read(actor)

    evaluation = _load_evaluation(session, intern_id, mentor_id, batch_id)
    if evaluation is None:
        raise NotFoundError(
            f"No evaluation found for intern_id={intern_id}, mentor_id={mentor_id}, batch_id={batch_id}."
        )
    return _evaluation_to_dict(evaluation)


def list_evaluations_for_intern(
    session: Session,
    actor: User,
    intern_id: int,
) -> list[dict[str, Any]]:
    """Return all evaluations for a given intern (all roles can read)."""
    _require_read(actor)

    evaluations = session.scalars(
        select(SupervisorEvaluation)
        .where(SupervisorEvaluation.intern_id == intern_id)
        .options(selectinload(SupervisorEvaluation.ratings))
        .order_by(SupervisorEvaluation.submitted_at.desc())
    ).all()

    return [_evaluation_to_dict(e) for e in evaluations]


def list_evaluations_for_batch(
    session: Session,
    actor: User,
    batch_id: int,
) -> list[dict[str, Any]]:
    """Return all evaluations for a batch (mentor and admin only)."""
    if actor.role not in {"mentor", "admin"}:
        raise ForbiddenError("Only mentors and admins can list batch evaluations.")

    evaluations = session.scalars(
        select(SupervisorEvaluation)
        .where(SupervisorEvaluation.batch_id == batch_id)
        .options(selectinload(SupervisorEvaluation.ratings))
        .order_by(SupervisorEvaluation.submitted_at.desc())
    ).all()

    return [_evaluation_to_dict(e) for e in evaluations]


def get_supported_parameters() -> list[dict[str, str]]:
    """Return the full parameter registry — useful for building evaluation forms."""
    return [{"parameter_key": key, **meta} for key, meta in EVALUATION_PARAMETERS.items()]


def get_supporting_signals(
    session: Session,
    actor: User,
    intern_id: int,
) -> dict[str, Any]:
    """Return read-only advisory signals from Corpus / GitLab / Learning for an intern.

    These signals are INFORMATIONAL ONLY — they must never auto-populate ratings.
    The mentor remains solely responsible for selecting the rating.

    Currently returns what is available from local DB (standup summaries).
    GitLab and Learning signals are placeholders for future integration
    (Issues #58 and others).
    """
    _require_read(actor)

    intern = session.get(User, intern_id)
    if intern is None:
        raise NotFoundError(f"Intern with id={intern_id} not found.")

    # ── Corpus standup signals ────────────────────────────────────────────────
    # We surface the intern's standup data as advisory signals.
    # Full standup text is not stored locally — only metadata is available here.
    # A richer signal can be obtained by calling standup_service separately.
    corpus_signals: list[str] = []
    if intern.corpus_username:
        corpus_signals.append(f"Standup submissions available for @{intern.corpus_username}")

    # ── GitLab signals ────────────────────────────────────────────────────────
    # Placeholder — full GitLab signal extraction requires a live GitLab client
    # and is handled by the compliance/weekly-performance endpoints.
    gitlab_signals: list[str] = []
    if intern.gitlab_username:
        gitlab_signals.append(f"GitLab activity available for @{intern.gitlab_username}")

    # ── Learning signals ──────────────────────────────────────────────────────
    # Planned integration Issue #58 — not yet implemented.
    learning_signals: list[str] = []

    # ── Trend Signals (Issue #95) ─────────────────────────────────────────────
    from internship_activity_tracker.application.trend_constants import MetricKey, TrendDirection
    from internship_activity_tracker.application.trend_service import get_metric_trend

    trend_signals: list[str] = []
    for metric_key in MetricKey:
        trend = get_metric_trend(session, intern_id, metric_key.value)
        direction = trend.get("direction")
        if direction is not None and direction != TrendDirection.UNKNOWN:
            delta = trend.get("delta")
            symbol = (
                "↑"
                if direction == TrendDirection.IMPROVING
                else ("↓" if direction == TrendDirection.DECLINING else "→")
            )
            trend_str = f"Trend ({metric_key.value.replace('_', ' ').title()}): {symbol} {direction.value.title()} ({delta:+.1f}%)"
            trend_signals.append(trend_str)

            # Append trend to specific signals
            if metric_key == MetricKey.STANDUP_COMPLETION_RATE:
                corpus_signals.append(trend_str)
            elif metric_key in (MetricKey.REVIEW_ITERATIONS_PER_MR, MetricKey.ACTIVITY_VOLUME):
                gitlab_signals.append(trend_str)
            elif metric_key == MetricKey.WORKLOG_SELF_APPROVAL_TIMELINESS:
                learning_signals.append(trend_str)

    return {
        "intern_id": intern_id,
        "corpus": {
            "description": "Standup updates, self-identified blockers, proposed next steps, volunteer work",
            "signals": corpus_signals or None,
        },
        "gitlab": {
            "description": (
                "Self-created issues, documentation contributions, "
                "refactoring work, MRs outside assigned tasks, optional proactive commits"
            ),
            "signals": gitlab_signals or None,
        },
        "learning": {
            "description": "Completed optional modules, bonus modules, optional learning activities (Issue #58)",
            "signals": learning_signals or None,
        },
        "trends": {
            "description": "Trend-based (Week-over-Week) Data Signals for Supervisor Evaluation Rubric Parameters",
            "signals": trend_signals or None,
        },
    }
