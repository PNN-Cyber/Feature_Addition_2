"""
API router for corroboration flags and checks.
"""

from __future__ import annotations

from typing import Optional

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy.orm import Session

# pyrefly: ignore [missing-import]
from app.dependencies import get_corpus_token, get_current_user, get_db, get_gitlab_client

# pyrefly: ignore [missing-import]
from app.schemas.corroboration import (
    CorroborationFlagResponse,
    ResolveFlagRequest,
    RunCheckRequest,
)
from internship_activity_tracker.application import corroboration_service
from internship_activity_tracker.application.exceptions import AppError
from internship_activity_tracker.application.serializers import corroboration_flag_to_dict
from internship_activity_tracker.infrastructure.models import User

router = APIRouter(tags=["Corroboration"])

_401 = {401: {"description": "Corpus login required."}}


@router.get(
    "/flags",
    response_model=list[CorroborationFlagResponse],
    summary="Get Corroboration Flags",
    description="Returns corroboration flags for scoped interns. Mentors see flags for interns in their batches; admins see all.",
    # pyrefly: ignore [bad-argument-type]
    responses=_401,
)
def get_flags(
    user_id: Optional[int] = Query(default=None, description="Filter by intern user ID."),
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    try:
        flags = corroboration_service.get_corroboration_flags(
            session=db,
            actor=current_user,
            user_id=user_id,
        )
        return [CorroborationFlagResponse(**corroboration_flag_to_dict(flag)) for flag in flags]
    except AppError as exc:
        raise HTTPException(status_code=exc.status_code, detail=exc.message) from exc


@router.post(
    "/flags/{flag_id}/resolve",
    response_model=CorroborationFlagResponse,
    summary="Resolve Corroboration Flag",
    description="Resolves/dismisses a corroboration flag with a note.",
    # pyrefly: ignore [bad-argument-type]
    responses={**_401, 403: {"description": "Access denied / Scoping mismatch."}},
)
def resolve_flag(
    flag_id: int,
    payload: ResolveFlagRequest,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    try:
        flag = corroboration_service.resolve_flag(
            session=db,
            actor=current_user,
            flag_id=flag_id,
            note=payload.note,
        )
        return CorroborationFlagResponse(**corroboration_flag_to_dict(flag))
    except AppError as exc:
        raise HTTPException(status_code=exc.status_code, detail=exc.message) from exc


@router.post(
    "/check",
    response_model=Optional[CorroborationFlagResponse],
    summary="Run Corroboration Check",
    description="Triggers the standup_without_activity check for an intern + date.",
    # pyrefly: ignore [bad-argument-type]
    responses={**_401, 403: {"description": "Access denied / Scoping mismatch."}},
)
def run_check(
    payload: RunCheckRequest,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
    corpus_token: str = Depends(get_corpus_token),
    client=Depends(get_gitlab_client),
):
    # Authorization checks
    if current_user.role not in ("mentor", "admin"):
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Only mentors and admins can run corroboration checks.",
        )

    target_user = db.get(User, payload.user_id)
    if not target_user:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Intern not found.")

    from internship_activity_tracker.application.access import can_access_batch

    if current_user.role == "mentor":
        if target_user.batch_id is None or not can_access_batch(db, current_user, target_user.batch_id):
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="You do not have access to this intern's batch.",
            )

    if payload.check_type not in ("standup_without_activity", "activity_without_standup"):
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"Invalid check_type: {payload.check_type}",
        )

    try:
        if payload.check_type == "activity_without_standup":
            flag = corroboration_service.run_activity_without_standup_check(
                session=db,
                gl_client=client,
                corpus_token=corpus_token,
                actor=current_user,
                user=target_user,
                check_date=payload.check_date,
            )
        else:
            flag = corroboration_service.run_standup_activity_check(
                session=db,
                gl_client=client,
                corpus_token=corpus_token,
                actor=current_user,
                user=target_user,
                check_date=payload.check_date,
            )
        if flag:
            return CorroborationFlagResponse(**corroboration_flag_to_dict(flag))
        return None
    except AppError as exc:
        raise HTTPException(status_code=exc.status_code, detail=exc.message) from exc
