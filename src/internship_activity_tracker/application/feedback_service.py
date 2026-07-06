"""
Business logic for Format 7 Post-Internship Feedback (issue-62).

Rules
─────
• Only interns can submit feedback.
• Feedback may only be submitted after BOTH faculty and mentor approvals exist.
  (Approval models from issues #55/#56 are checked via a graceful table probe;
   if the approval tables do not yet exist the check is skipped so this module
   remains forward-compatible when those issues land.)
• One submission per intern — attempts to submit again raise ConflictError.
• Feedback is immutable after submission — no service method mutates it.
• Overall approval (#57) is gated on feedback existence (check helper below).
"""

from __future__ import annotations

from datetime import datetime, timezone
from typing import Any

from sqlalchemy import select
from sqlalchemy.exc import OperationalError, ProgrammingError
from sqlalchemy.orm import Session, selectinload

from internship_activity_tracker.application.exceptions import (
    AppError,
    ConflictError,
    ForbiddenError,
    NotFoundError,
)
from internship_activity_tracker.application.feedback_constants import (
    CAREER_RELEVANCE_VALUES,
    FEEDBACK_STATEMENT_KEYS,
    LIKERT_RATING_VALUES,
    OVERALL_RATING_VALUES,
)
from internship_activity_tracker.infrastructure.models import (
    InternshipFeedback,
    InternshipFeedbackRating,
    User,
)

# ── Serialization helper ───────────────────────────────────────────────────────


def _feedback_to_dict(feedback: InternshipFeedback) -> dict[str, Any]:
    """Serialize an InternshipFeedback ORM object to a plain dict."""
    return {
        "id": feedback.id,
        "user_id": feedback.user_id,
        "career_relevance": feedback.career_relevance or "",
        "overall_rating": feedback.overall_rating or "",
        "work_description": feedback.work_description or "",
        "most_significant_accomplishment": feedback.most_significant_accomplishment or "",
        "dislikes": feedback.dislikes or "",
        "suggestions": feedback.suggestions or "",
        "submitted_at": feedback.submitted_at.isoformat() if feedback.submitted_at else "",
        "ratings": [
            {"statement_key": r.statement_key, "rating": r.rating}
            for r in sorted(feedback.ratings, key=lambda r: FEEDBACK_STATEMENT_KEYS.index(r.statement_key))
        ],
    }


# ── Approval prerequisite check ────────────────────────────────────────────────


def _check_approvals_exist(session: Session, user_id: int) -> None:
    """
    Verify that both faculty approval and mentor approval records exist for
    the given intern before allowing feedback submission.

    Forward-compatibility note
    ──────────────────────────
    Issues #55 (faculty approval) and #56 (mentor approval) have not yet been
    implemented.  When those tables land they will be named ``faculty_approvals``
    and ``mentor_approvals`` (assumed convention).  Until then this function
    probes for the tables; if they are absent (OperationalError / table not
    found) the check is **skipped** — the constraint is activated automatically
    once the tables exist.
    """
    try:
        from sqlalchemy import text

        # Probe for faculty_approvals
        faculty_exists = session.execute(
            text("SELECT 1 FROM faculty_approvals WHERE user_id = :uid AND status = 'approved' LIMIT 1"),
            {"uid": user_id},
        ).first()

        # Probe for mentor_approvals
        mentor_exists = session.execute(
            text("SELECT 1 FROM mentor_approvals WHERE user_id = :uid AND status = 'approved' LIMIT 1"),
            {"uid": user_id},
        ).first()

        if not faculty_exists or not mentor_exists:
            raise AppError(
                "Feedback can only be submitted after faculty and mentor approvals are complete.",
                status_code=422,
            )

    except (OperationalError, ProgrammingError):
        # Approval tables do not yet exist — skip the check (permissive mode)
        # We need session.rollback() because Postgres aborts the transaction on UndefinedTable
        session.rollback()


# ── Load helper ────────────────────────────────────────────────────────────────


def _load_feedback(session: Session, user_id: int) -> InternshipFeedback | None:
    """Return the feedback record for a given user_id, or None."""
    return session.scalar(
        select(InternshipFeedback)
        .options(selectinload(InternshipFeedback.ratings))
        .where(InternshipFeedback.user_id == user_id)
    )


# ── Public service methods ─────────────────────────────────────────────────────


def submit_feedback(session: Session, actor: User, payload: dict[str, Any]) -> dict[str, Any]:
    """
    Submit the post-internship feedback form (Format 7).

    Validations performed
    ─────────────────────
    1. Actor must be an intern.
    2. Both faculty and mentor approvals must exist.
    3. No existing feedback record for this intern (one-submission rule).
    4. ``career_relevance`` is a valid allowed value.
    5. ``overall_rating`` is a valid allowed value.
    6. ``ratings`` contains exactly one entry per Format 7 statement key.
    7. No duplicate statement keys in the ratings list.
    8. Every rating value is a valid Likert value.
    """
    if actor.role != "intern":
        raise ForbiddenError("Only interns can submit the post-internship feedback form.")

    # ── Business rule: approvals must exist ───────────────────────────────────
    _check_approvals_exist(session, actor.id)

    # ── Business rule: one submission only ────────────────────────────────────
    existing = _load_feedback(session, actor.id)
    if existing is not None:
        raise ConflictError("You have already submitted your internship feedback.")

    # ── Validate career_relevance ─────────────────────────────────────────────
    career_relevance = payload.get("career_relevance") or ""
    if career_relevance and career_relevance not in CAREER_RELEVANCE_VALUES:
        raise AppError(
            f"Invalid career_relevance '{career_relevance}'. Allowed values: {sorted(CAREER_RELEVANCE_VALUES)}.",
            status_code=422,
        )

    # ── Validate overall_rating ───────────────────────────────────────────────
    overall_rating = payload.get("overall_rating") or ""
    if overall_rating and overall_rating not in OVERALL_RATING_VALUES:
        raise AppError(
            f"Invalid overall_rating '{overall_rating}'. Allowed values: {sorted(OVERALL_RATING_VALUES)}.",
            status_code=422,
        )

    # ── Validate ratings list ─────────────────────────────────────────────────
    raw_ratings: list[dict[str, str]] = payload.get("ratings") or []

    # Check for duplicate statement keys
    seen_keys: set[str] = set()
    for item in raw_ratings:
        key = item.get("statement_key", "")
        if key in seen_keys:
            raise AppError(
                f"Duplicate statement key '{key}' in ratings. Each statement must appear exactly once.",
                status_code=422,
            )
        seen_keys.add(key)

    # Check for invalid statement keys
    invalid_keys = seen_keys - set(FEEDBACK_STATEMENT_KEYS)
    if invalid_keys:
        raise AppError(
            f"Unknown statement key(s): {sorted(invalid_keys)}. Valid keys are: {FEEDBACK_STATEMENT_KEYS}.",
            status_code=422,
        )

    # Check that exactly all 14 statement keys are present
    missing_keys = set(FEEDBACK_STATEMENT_KEYS) - seen_keys
    if missing_keys:
        raise AppError(
            f"Missing rating(s) for statement key(s): {sorted(missing_keys)}. All Format 7 statements must be rated.",
            status_code=422,
        )

    # Validate each rating value
    for item in raw_ratings:
        rating_value = item.get("rating", "")
        if rating_value not in LIKERT_RATING_VALUES:
            raise AppError(
                f"Invalid rating value '{rating_value}' for statement '{item.get('statement_key')}'. "
                f"Allowed values: {sorted(LIKERT_RATING_VALUES)}.",
                status_code=422,
            )

    # ── Persist ───────────────────────────────────────────────────────────────
    feedback = InternshipFeedback(
        user_id=actor.id,
        career_relevance=career_relevance or None,
        overall_rating=overall_rating or None,
        work_description=(payload.get("work_description") or "").strip() or None,
        most_significant_accomplishment=(payload.get("most_significant_accomplishment") or "").strip() or None,
        dislikes=(payload.get("dislikes") or "").strip() or None,
        suggestions=(payload.get("suggestions") or "").strip() or None,
        submitted_at=datetime.now(tz=timezone.utc),
    )
    session.add(feedback)
    session.flush()  # obtain feedback.id before inserting ratings

    for item in raw_ratings:
        session.add(
            InternshipFeedbackRating(
                feedback_id=feedback.id,
                statement_key=item["statement_key"],
                rating=item["rating"],
            )
        )
    session.flush()

    # Reload with ratings eagerly loaded for the response
    session.refresh(feedback)
    loaded = _load_feedback(session, actor.id)
    return _feedback_to_dict(loaded)  # type: ignore[arg-type]


def get_my_feedback(session: Session, actor: User) -> dict[str, Any] | None:
    """Return the current intern's own feedback record, or None if not submitted."""
    if actor.role != "intern":
        raise ForbiddenError("Only interns can access their own feedback via this endpoint.")
    feedback = _load_feedback(session, actor.id)
    return _feedback_to_dict(feedback) if feedback else None


def get_feedback_by_user(session: Session, actor: User, user_id: int) -> dict[str, Any]:
    """
    Return the feedback record for the specified user.

    Permission rules
    ─────────────────
    • intern     — can only read their own record.
    • mentor     — can read any intern in their assigned batches.
    • admin      — can read any record.
    """
    # Fetch the target user to validate existence
    target = session.scalar(
        select(User).options(selectinload(User.batch), selectinload(User.mentor_batches)).where(User.id == user_id)
    )
    if target is None:
        raise NotFoundError("User not found.")

    # Permission check
    if actor.role == "intern":
        if actor.id != user_id:
            raise ForbiddenError("You can only view your own feedback.")
    elif actor.role == "mentor":
        allowed_batch_ids = {assignment.batch_id for assignment in actor.mentor_batches}
        if target.batch_id not in allowed_batch_ids:
            raise ForbiddenError("You do not have access to this intern's feedback.")
    # admin has unrestricted access

    feedback = _load_feedback(session, user_id)
    if feedback is None:
        raise NotFoundError("No feedback submitted for this user yet.")
    return _feedback_to_dict(feedback)


def feedback_exists(session: Session, user_id: int) -> bool:
    """
    Return True if the intern has submitted their post-internship feedback.

    Used by the overall approval service (#57) to gate approval:
        if not feedback_service.feedback_exists(session, intern_id):
            raise AppError(
                "Cannot grant overall approval — intern has not submitted "
                "their post-internship feedback form."
            )
    """
    result = session.execute(select(InternshipFeedback.id).where(InternshipFeedback.user_id == user_id)).first()
    return result is not None


def get_feedback_status(session: Session, user_id: int) -> dict[str, Any]:
    """
    Return a lightweight status dict for dashboard display.

    Returns
    ───────
    {
        "submitted": bool,
        "submitted_at": str | None  # ISO 8601 if submitted, else None
    }
    """
    feedback = session.scalar(select(InternshipFeedback).where(InternshipFeedback.user_id == user_id))
    if feedback is None:
        return {"submitted": False, "submitted_at": None}
    return {
        "submitted": True,
        "submitted_at": feedback.submitted_at.isoformat() if feedback.submitted_at else None,
    }
