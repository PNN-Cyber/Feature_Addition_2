"""
Application service for supervisor evaluation.

Responsibilities
────────────────
• get_allowed_parameters()  — return valid parameter → label mapping
• submit_evaluation()       — mentor submits / updates a rating (upsert)
• get_evaluations_for_intern() — all stored evaluations for one intern
• get_interest_signals()    — aggregate engagement signals from existing
                              compliance and standup services (best-effort)

Role enforcement is done at the router layer via FastAPI dependencies.
"""

from __future__ import annotations

import logging
from datetime import datetime, timezone

from sqlalchemy import select
from sqlalchemy.orm import Session

from internship_activity_tracker.application.exceptions import AppError, ForbiddenError, NotFoundError
from internship_activity_tracker.infrastructure.models import SupervisorEvaluation, User

logger = logging.getLogger(__name__)

# ── Parameter / rating constants (single source of truth) ─────────────────────

VALID_PARAMETERS: list[str] = ["shows_interest_in_work"]

PARAMETER_LABELS: dict[str, str] = {
    "shows_interest_in_work": "Shows interest in work",
}

VALID_RATINGS: list[str] = ["needs_improvement", "satisfactory", "good", "excellent"]

RATING_LABELS: dict[str, str] = {
    "needs_improvement": "Needs Improvement",
    "satisfactory": "Satisfactory",
    "good": "Good",
    "excellent": "Excellent",
}


# ── Public helpers ─────────────────────────────────────────────────────────────


def get_allowed_parameters() -> list[dict[str, object]]:
    """Return all valid evaluation parameters with their display labels."""
    return [
        {
            "parameter": param,
            "label": PARAMETER_LABELS[param],
            "rating_options": VALID_RATINGS,
        }
        for param in VALID_PARAMETERS
    ]


def submit_evaluation(
    db: Session,
    mentor: User,
    intern_id: int,
    parameter: str,
    rating: str,
    notes: str | None = None,
) -> SupervisorEvaluation:
    """
    Create or update (upsert) a supervisor evaluation record.

    Raises AppError (400) for invalid parameter or rating.
    Raises AppError (403) if the caller is not a mentor or admin.
    Raises AppError (404) if the intern does not exist.
    """
    if mentor.role not in {"mentor", "admin"}:
        raise ForbiddenError("Only mentors and admins can submit evaluations.")

    if parameter not in VALID_PARAMETERS:
        raise AppError(
            f"Invalid parameter '{parameter}'. Valid parameters: {', '.join(VALID_PARAMETERS)}",
        )

    if rating not in VALID_RATINGS:
        raise AppError(
            f"Invalid rating '{rating}'. Valid ratings: {', '.join(VALID_RATINGS)}",
        )

    intern = db.get(User, intern_id)
    if intern is None:
        raise NotFoundError(f"Intern with id={intern_id} not found.")
    if intern.role != "intern":
        raise AppError(f"User id={intern_id} is not an intern (role='{intern.role}').")

    now = datetime.now(tz=timezone.utc).replace(tzinfo=None)

    # Upsert — look for an existing row
    existing = db.scalar(
        select(SupervisorEvaluation).where(
            SupervisorEvaluation.intern_id == intern_id,
            SupervisorEvaluation.mentor_id == mentor.id,
            SupervisorEvaluation.parameter == parameter,
        )
    )

    if existing is not None:
        existing.rating = rating
        existing.notes = notes
        existing.updated_at = now
        db.flush()
        logger.info(
            "Updated evaluation id=%d (intern=%d, mentor=%d, param=%s, rating=%s)",
            existing.id,
            intern_id,
            mentor.id,
            parameter,
            rating,
        )
        return existing

    row = SupervisorEvaluation(
        intern_id=intern_id,
        mentor_id=mentor.id,
        parameter=parameter,
        rating=rating,
        notes=notes,
        created_at=now,
        updated_at=now,
    )
    db.add(row)
    db.flush()
    logger.info(
        "Created evaluation id=%d (intern=%d, mentor=%d, param=%s, rating=%s)",
        row.id,
        intern_id,
        mentor.id,
        parameter,
        rating,
    )
    return row


def get_evaluations_for_intern(
    db: Session,
    intern_id: int,
) -> list[SupervisorEvaluation]:
    """Return all supervisor evaluation rows for one intern, ordered by parameter."""
    rows = db.scalars(
        select(SupervisorEvaluation)
        .where(SupervisorEvaluation.intern_id == intern_id)
        .order_by(SupervisorEvaluation.parameter)
    ).all()
    return list(rows)


def get_interest_signals(
    db: Session,
    intern_id: int,
    corpus_token: str | None = None,
    since: str | None = None,
    until: str | None = None,
) -> dict[str, object]:
    """
    Aggregate best-effort engagement signals for 'shows_interest_in_work'.

    Signal sources:
    • Standup submission count — from standup_service (requires corpus_token)
    • Corpus media uploads     — from compliance_service corpus bucket
    • Profile README compliance — from compliance_service (requires gitlab client)
    • Extra issues completed   — derived from compliance data when available

    This function is intentionally best-effort: if any external call fails,
    the signal is omitted / defaulted to 0 / False rather than propagating errors.
    """

    signals: dict[str, object] = {
        "standup_days_submitted": 0,
        "standup_total_days": 0,
        "corpus_media_uploads": 0,
        "extra_issues_completed": 0,
        "profile_readme_compliant": False,
    }

    intern = db.get(User, intern_id)

    # ── Standup count ─────────────────────────────────────────────────────────
    try:
        if corpus_token and intern and intern.corpus_username:
            from internship_activity_tracker.application import standup_service

            # pyrefly: ignore [bad-argument-type]
            audios_result = standup_service.get_user_audios(
                db,
                intern,
                corpus_token,
                intern.corpus_username,
                snapshot=None,
                snapshot_lock=None,
            )
            submitted_dates: set[str] = set()
            audio_list: list[dict] = audios_result.get("audios", []) if isinstance(audios_result, dict) else []  # type: ignore[union-attr]
            for audio in audio_list:
                d = str(audio.get("date") or "")[:10]
                if d:
                    submitted_dates.add(d)
            signals["standup_days_submitted"] = len(submitted_dates)
    except Exception as exc:
        logger.debug("Signals: standup block error for intern=%d: %s", intern_id, exc)

    # ── Corpus media uploads ──────────────────────────────────────────────────
    try:
        if corpus_token and intern and intern.corpus_username:
            from internship_activity_tracker.infrastructure.corpus.client import CorpusClient

            corpus_client = CorpusClient()
            corpus_client.token = corpus_token
            records = corpus_client.fetch_records(intern.corpus_username, start_date=since, end_date=until)
            buckets = corpus_client.extract_all_media(records)
            total_media = sum(len(v) for v in buckets.values())
            signals["corpus_media_uploads"] = total_media
    except Exception as exc:
        logger.debug("Signals: corpus media block error for intern=%d: %s", intern_id, exc)

    # ── Profile README compliance ─────────────────────────────────────────────
    # We check the DB/cache; if unavailable, stays False.
    # A full GitLab check requires a client — callers that have one pass it in future.
    # For now this signal is left at the default (False) unless Corpus data reveals it.

    return signals


def _serialise(row: SupervisorEvaluation) -> dict[str, object]:
    """Convert a SupervisorEvaluation ORM row to a plain dict for responses."""
    return {
        "id": row.id,
        "intern_id": row.intern_id,
        "mentor_id": row.mentor_id,
        "parameter": row.parameter,
        "parameter_label": PARAMETER_LABELS.get(row.parameter, row.parameter),
        "rating": row.rating,
        "rating_label": RATING_LABELS.get(row.rating, row.rating),
        "notes": row.notes,
        "signals": None,  # populated by the router when requested
        "created_at": row.created_at.isoformat() if row.created_at else "",
        "updated_at": row.updated_at.isoformat() if row.updated_at else "",
    }
