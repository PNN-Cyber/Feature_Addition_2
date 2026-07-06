from __future__ import annotations

from typing import Optional

from fastapi import APIRouter, Depends, Query
from sqlalchemy.orm import Session

# pyrefly: ignore [missing-import]
from app.dependencies import get_current_user, get_db, get_gitlab_client, require_mentor_or_admin

# pyrefly: ignore [missing-import]
from app.schemas.knowledge_sharing import (
    DetectEventsPayload,
    DetectEventsResponse,
    KnowledgeSharingEventListResponse,
    KnowledgeSharingEventRecord,
    PeerKudosPayload,
)
from internship_activity_tracker.application import knowledge_sharing_service
from internship_activity_tracker.infrastructure.models import User

router = APIRouter(tags=["Knowledge Sharing"])

_401 = {401: {"description": "Corpus login required."}}


@router.post(
    "/kudos",
    response_model=KnowledgeSharingEventRecord,
    summary="Give Peer Kudos",
    description="Thank a current or former teammate for helping you out.",
    responses={**_401, 403: {"description": "Recipient is not a current or former teammate."}},
)
def give_peer_kudos(
    payload: PeerKudosPayload,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    return KnowledgeSharingEventRecord(
        **knowledge_sharing_service.give_peer_kudos(db, current_user, payload.recipient_user_id, payload.note)
    )


@router.get(
    "/events",
    response_model=KnowledgeSharingEventListResponse,
    summary="List Knowledge-Sharing Events",
    description=(
        "Interns see their own events (given and received) by default. Mentors/admins may pass "
        "user_id to view a specific intern's events."
    ),
    # pyrefly: ignore [bad-argument-type]
    responses=_401,
)
def list_events(
    user_id: Optional[int] = Query(default=None),
    direction: Optional[str] = Query(default=None, description="'given' or 'received'; omit for both."),
    source_type: Optional[str] = Query(default=None),
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    return KnowledgeSharingEventListResponse(
        events=[
            KnowledgeSharingEventRecord(**row)
            for row in knowledge_sharing_service.list_events(
                db, current_user, user_id=user_id, direction=direction, source_type=source_type
            )
        ]
    )


@router.post(
    "/detect",
    response_model=DetectEventsResponse,
    summary="Detect Knowledge-Sharing Events",
    description=(
        "Mentor/admin-triggered on-demand mining of MR/issue comment mentions and README/CONTRIBUTING "
        "edits across the given GitLab projects. Idempotent — re-running does not create duplicates."
    ),
    responses={**_401, 403: {"description": "Mentor or admin access required."}},
)
def detect_events(
    payload: DetectEventsPayload,
    db: Session = Depends(get_db),
    gl_client=Depends(get_gitlab_client),
    current_user: User = Depends(require_mentor_or_admin),
):
    return DetectEventsResponse(
        **knowledge_sharing_service.detect_events(
            db, gl_client, current_user, project_ids=payload.project_ids, since=payload.since, until=payload.until
        )
    )
