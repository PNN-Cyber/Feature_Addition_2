from __future__ import annotations

from typing import Any

from fastapi import APIRouter, Depends, status
from sqlalchemy.orm import Session

# pyrefly: ignore [missing-import]
from app.dependencies import get_current_user, get_db

# pyrefly: ignore [missing-import]
from app.schemas.extension_request import (
    ExtensionRequestCreate,
    ExtensionRequestResponse,
    ExtensionRequestReview,
)
from internship_activity_tracker.application import extension_request_service
from internship_activity_tracker.infrastructure.models import User

router = APIRouter(tags=["Extension Requests"])

_401: dict[int | str, dict[str, Any]] = {401: {"description": "Corpus login required."}}
_403: dict[int | str, dict[str, Any]] = {403: {"description": "Permission denied."}}
_404: dict[int | str, dict[str, Any]] = {404: {"description": "Request not found."}}


@router.post(
    "/",
    response_model=ExtensionRequestResponse,
    status_code=status.HTTP_201_CREATED,
    summary="Submit Extension Request",
    description="Submits a new internship duration extension request (interns only).",
    responses={**_401, **_403},
)
def submit_request(
    payload: ExtensionRequestCreate,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    return ExtensionRequestResponse(**extension_request_service.create_request(db, current_user, payload.model_dump()))


@router.get(
    "/",
    response_model=list[ExtensionRequestResponse],
    summary="List Extension Requests",
    description=(
        "Retrieves extension requests visible to the current user. "
        "Interns see only their own requests. Mentors see requests in their batches. "
        "Admins see all requests."
    ),
    responses=_401,
)
def list_requests(
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    return [ExtensionRequestResponse(**r) for r in extension_request_service.list_requests(db, current_user)]


@router.get(
    "/{id}",
    response_model=ExtensionRequestResponse,
    summary="Get Extension Request Details",
    description="Retrieves details for a single extension request.",
    responses={**_401, **_403, **_404},
)
def get_request_details(
    id: int,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    return ExtensionRequestResponse(**extension_request_service.get_request(db, current_user, id))


@router.post(
    "/{id}/review",
    response_model=ExtensionRequestResponse,
    summary="Review Extension Request",
    description="Approve or reject a pending extension request (Incharge only).",
    responses={**_401, **_403, **_404},
)
def review_request(
    id: int,
    payload: ExtensionRequestReview,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    return ExtensionRequestResponse(
        **extension_request_service.review_request(db, current_user, id, payload.model_dump())
    )
