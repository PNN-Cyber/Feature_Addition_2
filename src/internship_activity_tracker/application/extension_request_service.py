from __future__ import annotations

import datetime

from sqlalchemy import select
from sqlalchemy.orm import Session, selectinload

from internship_activity_tracker.application.exceptions import ConflictError, ForbiddenError, NotFoundError
from internship_activity_tracker.application.serializers import extension_request_to_dict
from internship_activity_tracker.infrastructure.models import ExtensionRequest, User


def create_request(session: Session, actor: User, payload: dict) -> dict:
    if actor.role != "intern":
        raise ForbiddenError("Only interns can submit extension requests.")

    if not actor.batch or not actor.batch.end_date:
        raise ConflictError("No baseline internship end date determined (no batch assigned).")

    requested_weeks = payload.get("requested_weeks")
    if not isinstance(requested_weeks, int) or requested_weeks < 1 or requested_weeks > 26:
        raise ConflictError("Requested weeks must be between 1 and 26.")

    sop = payload.get("sop", "").strip()
    if not sop:
        raise ConflictError("SOP is required and cannot be empty.")

    summary_document_id = payload.get("summary_document_id")
    if summary_document_id is None:
        raise ConflictError("Summary document snapshot reference is required.")

    # Check for pending request
    pending_exists = session.scalar(
        select(ExtensionRequest).where(
            ExtensionRequest.user_id == actor.id,
            ExtensionRequest.status == "pending",
        )
    )
    if pending_exists is not None:
        raise ConflictError("There is already a pending extension request.")

    current_end_date = actor.extended_until or actor.batch.end_date  # pyrefly: ignore [missing-attribute]
    try:
        current_dt = datetime.date.fromisoformat(current_end_date)
    except ValueError as exc:
        raise ConflictError(f"Invalid current end date format: {current_end_date}") from exc

    requested_dt = current_dt + datetime.timedelta(weeks=requested_weeks)
    requested_end_date = requested_dt.isoformat()

    submitted_at = datetime.datetime.now(datetime.timezone.utc).isoformat()

    new_req = ExtensionRequest(
        user_id=actor.id,
        requested_weeks=requested_weeks,
        current_end_date=current_end_date,
        requested_end_date=requested_end_date,
        summary_document_id=summary_document_id,
        sop=sop,
        status="pending",
        submitted_at=submitted_at,
    )
    session.add(new_req)
    session.flush()
    # Refresh to load relationships (User name, etc.)
    session.refresh(new_req)
    return extension_request_to_dict(new_req)


def review_request(session: Session, actor: User, request_id: int, payload: dict) -> dict:
    if actor.role not in {"mentor", "admin"}:
        raise ForbiddenError("Only Incharges (mentors or admins) can review extension requests.")

    req = session.scalar(
        select(ExtensionRequest).options(selectinload(ExtensionRequest.user)).where(ExtensionRequest.id == request_id)
    )
    if req is None:
        raise NotFoundError("Extension request not found.")

    if req.status != "pending":
        raise ConflictError("This request has already been reviewed.")

    action = payload.get("action")
    if action not in {"approve", "reject"}:
        raise ConflictError("Action must be 'approve' or 'reject'.")

    comments = payload.get("comments", "").strip() or None

    if action == "approve":
        req.status = "approved"
        # Update user extended_until
        req.user.extended_until = req.requested_end_date  # pyrefly: ignore [missing-attribute]
    else:
        req.status = "rejected"

    req.reviewed_by = actor.id
    req.reviewed_at = datetime.datetime.now(datetime.timezone.utc).isoformat()
    req.comments = comments

    session.flush()
    return extension_request_to_dict(req)


def list_requests(session: Session, actor: User) -> list[dict]:
    query = (
        select(ExtensionRequest)
        .options(
            selectinload(ExtensionRequest.user),
            selectinload(ExtensionRequest.reviewer),
        )
        .order_by(ExtensionRequest.submitted_at.desc())
    )

    if actor.role == "intern":
        query = query.where(ExtensionRequest.user_id == actor.id)
    elif actor.role == "mentor":
        allowed_batch_ids = [assignment.batch_id for assignment in actor.mentor_batches]
        query = query.join(User, ExtensionRequest.user_id == User.id).where(User.batch_id.in_(allowed_batch_ids))

    reqs = session.scalars(query).all()
    return [extension_request_to_dict(r) for r in reqs]


def get_request(session: Session, actor: User, request_id: int) -> dict:
    req = session.scalar(
        select(ExtensionRequest)
        .options(
            selectinload(ExtensionRequest.user),
            selectinload(ExtensionRequest.reviewer),
        )
        .where(ExtensionRequest.id == request_id)
    )
    if req is None:
        raise NotFoundError("Extension request not found.")

    if actor.role == "intern" and req.user_id != actor.id:
        raise ForbiddenError("You do not have permission to view this request.")
    elif actor.role == "mentor":
        allowed_batch_ids = {assignment.batch_id for assignment in actor.mentor_batches}
        if req.user.batch_id not in allowed_batch_ids:
            raise ForbiddenError("You do not have permission to view this request.")

    return extension_request_to_dict(req)
