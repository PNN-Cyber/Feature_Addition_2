"""Deadline correction/intervention workflow routes."""

from fastapi import APIRouter, Depends, Query
from sqlalchemy.orm import Session

# pyrefly: ignore [missing-import]
from app.dependencies import get_current_user, get_db

# pyrefly: ignore [missing-import]
from app.schemas.roster import (
    DeadlineInterventionListResponse,
    DeadlineInterventionPayload,
    DeadlineInterventionRecord,
    DeadlineInterventionResolvePayload,
)
from internship_activity_tracker.application import deadline_intervention_service
from internship_activity_tracker.infrastructure.models import User

router = APIRouter(tags=["Deadline Interventions"])


@router.get("", response_model=DeadlineInterventionListResponse)
def list_deadline_interventions(
    status: str | None = Query(default=None, description="Filter by open, acknowledged, or resolved."),
    intern_id: int | None = Query(default=None, description="Filter to one intern."),
    batch_id: int | None = Query(default=None, description="Filter to one batch."),
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    return DeadlineInterventionListResponse(
        interventions=[
            DeadlineInterventionRecord(**row)
            for row in deadline_intervention_service.list_interventions(
                db,
                current_user,
                status=status,
                intern_id=intern_id,
                batch_id=batch_id,
            )
        ]
    )


@router.post("", response_model=DeadlineInterventionRecord)
def create_deadline_intervention(
    payload: DeadlineInterventionPayload,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    return DeadlineInterventionRecord(
        **deadline_intervention_service.create_intervention(
            db,
            current_user,
            intern_id=payload.intern_id,
            deadline_type=payload.deadline_type,
            reason=payload.reason,
        )
    )


@router.post("/{intervention_id}/acknowledge", response_model=DeadlineInterventionRecord)
def acknowledge_deadline_intervention(
    intervention_id: int,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    return DeadlineInterventionRecord(
        **deadline_intervention_service.acknowledge_intervention(db, current_user, intervention_id)
    )


@router.post("/{intervention_id}/resolve", response_model=DeadlineInterventionRecord)
def resolve_deadline_intervention(
    intervention_id: int,
    payload: DeadlineInterventionResolvePayload,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    return DeadlineInterventionRecord(
        **deadline_intervention_service.resolve_intervention(
            db,
            current_user,
            intervention_id,
            resolution_note=payload.resolution_note,
        )
    )
