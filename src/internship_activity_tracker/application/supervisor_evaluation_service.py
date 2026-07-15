from __future__ import annotations

from datetime import date, datetime
from typing import Any, TypedDict

from sqlalchemy import select
from sqlalchemy.orm import Session, selectinload

from internship_activity_tracker.application.access import can_access_batch
from internship_activity_tracker.application.exceptions import ConflictError, ForbiddenError, NotFoundError
from internship_activity_tracker.infrastructure.models import (
    Batch,
    SupervisorEvaluation,
    SupervisorEvaluationRating,
    User,
)

RATING_VALUES = ("needs_improvement", "satisfactory", "good", "excellent")
PARAMETER_KEY_GIVES_PROFESSIONAL_APPEARANCE = "gives_professional_appearance"
PARAMETER_KEY_SHOWS_GOOD_JUDGMENT = "shows_good_judgment"
PARAMETER_KEY_DEMONSTRATES_CREATIVITY = "demonstrates_creativity"


class SupervisorEvaluationParameterDefinition(TypedDict):
    parameter_key: str
    label: str
    description: str
    supporting_signal_keys: list[str]


PARAMETERS: dict[str, SupervisorEvaluationParameterDefinition] = {
    PARAMETER_KEY_GIVES_PROFESSIONAL_APPEARANCE: {
        "parameter_key": PARAMETER_KEY_GIVES_PROFESSIONAL_APPEARANCE,
        "label": "Gives a professional appearance",
        "description": "Presentation and professionalism in intern-facing interactions, meetings, and demos.",
        "supporting_signal_keys": ["standup_audio_presentation_quality", "presentation_demo_submissions"],
    },
    PARAMETER_KEY_SHOWS_GOOD_JUDGMENT: {
        "parameter_key": PARAMETER_KEY_SHOWS_GOOD_JUDGMENT,
        "label": "Shows good judgment",
        "description": "Sound decision-making when facing ambiguous or unexpected situations.",
        "supporting_signal_keys": [
            "merge_request_scope_and_risk",
            "review_discussion_technical_decisions",
            "project_assessment_concept_application",
        ],
    },
    PARAMETER_KEY_DEMONSTRATES_CREATIVITY: {
        "parameter_key": PARAMETER_KEY_DEMONSTRATES_CREATIVITY,
        "label": "Demonstrates creativity/originality",
        "description": "Brings novel approaches or ideas rather than only following instructions.",
        "supporting_signal_keys": [
            "commit_and_mr_originality",
            "voluntary_tooling_or_automation_contributions",
            "project_submission_originality",
        ],
    },
}


def _today() -> date:
    return date.today()


def _validate_rating_value(rating: str) -> None:
    if rating not in RATING_VALUES:
        raise ConflictError(f"rating must be one of: {', '.join(RATING_VALUES)}.")


def _validate_parameter_key(parameter_key: str) -> None:
    if parameter_key not in PARAMETERS:
        raise ConflictError(f"Unsupported supervisor evaluation parameter_key: {parameter_key}.")


def _require_rater(actor: User) -> None:
    if actor.role not in {"mentor", "admin"}:
        raise ForbiddenError("Only mentors and admins can submit supervisor evaluations.")


def _can_read_evaluation(session: Session, actor: User, evaluation: SupervisorEvaluation) -> bool:
    if actor.role == "admin":
        return True
    if actor.role == "mentor":
        return evaluation.mentor_id == actor.id or can_access_batch(session, actor, evaluation.batch_id)
    if actor.role in {"intern", "faculty", "incharge"}:
        return actor.id == evaluation.intern_id or (
            actor.batch_id is not None and actor.batch_id == evaluation.batch_id
        )
    return False


def _get_target_intern(session: Session, intern_id: int) -> User:
    intern = session.get(User, intern_id)
    if intern is None:
        raise NotFoundError("Intern not found.")
    if intern.role != "intern":
        raise ConflictError("Supervisor evaluations can only be created for interns.")
    if intern.batch_id is None:
        raise ConflictError("Intern must belong to a batch before evaluation.")
    return intern


def _get_batch(session: Session, batch_id: int) -> Batch:
    batch = session.get(Batch, batch_id)
    if batch is None:
        raise NotFoundError("Batch not found.")
    return batch


def _require_intern_batch_access(session: Session, actor: User, intern: User) -> None:
    batch_id = intern.batch_id
    if batch_id is None:
        raise ConflictError("Intern must belong to a batch before evaluation.")
    if not can_access_batch(session, actor, batch_id):
        raise ForbiddenError("You do not have access to this intern's batch.")


def parameter_metadata() -> list[dict[str, Any]]:
    return [
        {
            **definition,
            "scale": list(RATING_VALUES),
            "supporting_signals": _supporting_signals_for_parameter(definition["parameter_key"]),
        }
        for definition in PARAMETERS.values()
    ]


def _supporting_signals_for_parameter(parameter_key: str) -> list[dict[str, Any]]:
    if parameter_key == PARAMETER_KEY_GIVES_PROFESSIONAL_APPEARANCE:
        return [
            {
                "signal_key": "standup_audio_presentation_quality",
                "label": "Standup audio presentation quality",
                "description": "Use recent standup audio for clarity, preparedness, and professional delivery cues.",
                "source": "corpus.swecha.org",
                "availability": "available_when_standup_audio_exists",
                "read_only": True,
            },
            {
                "signal_key": "presentation_demo_submissions",
                "label": "Presentation/demo submissions",
                "description": "Use submitted presentations or demos when the curriculum includes them.",
                "source": "learning.swecha.org",
                "availability": "pending_learning_integration",
                "read_only": True,
            },
        ]
    if parameter_key == PARAMETER_KEY_SHOWS_GOOD_JUDGMENT:
        return [
            {
                "signal_key": "merge_request_scope_and_risk",
                "label": "Merge request scope and risk",
                "description": "Use recent merge requests for signs of appropriately scoped, low-risk changes.",
                "source": "code.swecha.org",
                "availability": "available_when_gitlab_merge_requests_exist",
                "read_only": True,
            },
            {
                "signal_key": "review_discussion_technical_decisions",
                "label": "Review discussion technical decisions",
                "description": "Use review discussion threads for evidence of sound technical decisions.",
                "source": "code.swecha.org",
                "availability": "available_when_review_discussions_exist",
                "read_only": True,
            },
            {
                "signal_key": "project_assessment_concept_application",
                "label": "Project assessment concept application",
                "description": "Use project-based assessments for correct application of learned concepts.",
                "source": "learning.swecha.org",
                "availability": "pending_learning_integration",
                "read_only": True,
            },
        ]
    if parameter_key == PARAMETER_KEY_DEMONSTRATES_CREATIVITY:
        return [
            {
                "signal_key": "commit_and_mr_originality",
                "label": "Commit/MR originality",
                "description": "Use commit messages and merge request descriptions for evidence of novel approaches.",
                "source": "code.swecha.org",
                "availability": "available_when_gitlab_activity_exists",
                "read_only": True,
            },
            {
                "signal_key": "voluntary_tooling_or_automation_contributions",
                "label": "Voluntary tooling/automation contributions",
                "description": "Use repository activity for contributions to tooling or automation beyond assigned tasks.",
                "source": "code.swecha.org",
                "availability": "available_when_gitlab_activity_exists",
                "read_only": True,
            },
            {
                "signal_key": "project_submission_originality",
                "label": "Project submission originality",
                "description": "Use project submissions for originality relative to templated or boilerplate solutions.",
                "source": "learning.swecha.org",
                "availability": "pending_learning_integration",
                "read_only": True,
            },
        ]
    return []


def form_for_intern(session: Session, actor: User, intern_id: int) -> dict[str, Any]:
    _require_rater(actor)
    intern = _get_target_intern(session, intern_id)
    _require_intern_batch_access(session, actor, intern)
    batch_id = intern.batch_id
    if batch_id is None:
        raise ConflictError("Intern must belong to a batch before evaluation.")
    return {
        "intern_id": intern.id,
        "intern_name": intern.name,
        "batch_id": batch_id,
        "batch_name": intern.batch.name if intern.batch else "",
        "parameters": parameter_metadata(),
    }


def create_evaluation(
    session: Session,
    actor: User,
    *,
    intern_id: int,
    ratings: list[dict[str, Any]],
    evaluation_date: date | None = None,
    notes: str | None = None,
) -> dict[str, Any]:
    _require_rater(actor)
    intern = _get_target_intern(session, intern_id)
    _require_intern_batch_access(session, actor, intern)
    batch_id = intern.batch_id
    if batch_id is None:
        raise ConflictError("Intern must belong to a batch before evaluation.")
    batch = _get_batch(session, batch_id)
    if not ratings:
        raise ConflictError("At least one rating is required.")

    seen: set[str] = set()
    evaluation = SupervisorEvaluation(
        intern_id=intern.id,
        mentor_id=actor.id,
        batch_id=batch.id,
        evaluation_date=evaluation_date or _today(),
        notes=notes,
        created_at=datetime.utcnow(),
        updated_at=datetime.utcnow(),
    )
    session.add(evaluation)
    session.flush()

    for item in ratings:
        parameter_key = str(item.get("parameter_key") or "").strip()
        rating = str(item.get("rating") or "").strip()
        comment = item.get("comment")
        _validate_parameter_key(parameter_key)
        _validate_rating_value(rating)
        if parameter_key in seen:
            raise ConflictError(f"Duplicate rating for parameter_key: {parameter_key}.")
        seen.add(parameter_key)
        session.add(
            SupervisorEvaluationRating(
                evaluation_id=evaluation.id,
                parameter_key=parameter_key,
                rating=rating,
                comment=comment,
            )
        )

    session.flush()
    session.refresh(evaluation)
    return serialize_evaluation(evaluation)


def get_evaluation(session: Session, actor: User, evaluation_id: int) -> dict[str, Any]:
    evaluation = session.scalar(
        select(SupervisorEvaluation)
        .options(
            selectinload(SupervisorEvaluation.intern).selectinload(User.batch),
            selectinload(SupervisorEvaluation.mentor),
            selectinload(SupervisorEvaluation.batch),
            selectinload(SupervisorEvaluation.ratings),
        )
        .where(SupervisorEvaluation.id == evaluation_id)
    )
    if evaluation is None:
        raise NotFoundError("Supervisor evaluation not found.")
    if not _can_read_evaluation(session, actor, evaluation):
        raise ForbiddenError("You do not have access to this supervisor evaluation.")
    return serialize_evaluation(evaluation)


def list_evaluations(session: Session, actor: User, *, intern_id: int | None = None) -> list[dict[str, Any]]:
    stmt = (
        select(SupervisorEvaluation)
        .options(
            selectinload(SupervisorEvaluation.intern).selectinload(User.batch),
            selectinload(SupervisorEvaluation.mentor),
            selectinload(SupervisorEvaluation.batch),
            selectinload(SupervisorEvaluation.ratings),
        )
        .order_by(SupervisorEvaluation.evaluation_date.desc(), SupervisorEvaluation.id.desc())
    )
    if intern_id is not None:
        stmt = stmt.where(SupervisorEvaluation.intern_id == intern_id)
    rows = session.scalars(stmt).all()
    return [serialize_evaluation(row) for row in rows if _can_read_evaluation(session, actor, row)]


def serialize_evaluation(evaluation: SupervisorEvaluation) -> dict[str, Any]:
    ratings_by_key = {rating.parameter_key: rating for rating in evaluation.ratings}
    return {
        "id": evaluation.id,
        "intern_id": evaluation.intern_id,
        "intern_name": evaluation.intern.name if evaluation.intern else "",
        "mentor_id": evaluation.mentor_id,
        "mentor_name": evaluation.mentor.name if evaluation.mentor else "",
        "batch_id": evaluation.batch_id,
        "batch_name": evaluation.batch.name if evaluation.batch else "",
        "evaluation_date": evaluation.evaluation_date.isoformat(),
        "notes": evaluation.notes or "",
        "ratings": [
            _serialize_rating(parameter_key, ratings_by_key[parameter_key])
            for parameter_key in PARAMETERS
            if parameter_key in ratings_by_key
        ],
        "parameters": parameter_metadata(),
    }


def _serialize_rating(parameter_key: str, rating: SupervisorEvaluationRating) -> dict[str, Any]:
    definition = PARAMETERS[parameter_key]
    return {
        "parameter_key": parameter_key,
        "label": definition["label"],
        "rating": rating.rating,
        "comment": rating.comment or "",
        "scale": list(RATING_VALUES),
        "supporting_signals": _supporting_signals_for_parameter(parameter_key),
    }
