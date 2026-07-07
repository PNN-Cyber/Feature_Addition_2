from __future__ import annotations

from fastapi import APIRouter, Depends, Query
from sqlalchemy.orm import Session

from app.dependencies import get_current_user, get_db, require_mentor_or_admin
from app.schemas.milestones import (
    MilestoneListResponse,
    MilestonePayload,
    MilestoneRecord,
    MilestoneUpdatePayload,
    TaskListResponse,
    TaskPayload,
    TaskRecord,
)
from internship_activity_tracker.application import milestone_service
from internship_activity_tracker.infrastructure.models import User

router = APIRouter(tags=["Milestones"])

_401 = {401: {"description": "Corpus login required."}}
_403 = {403: {"description": "Mentor or admin access required."}}
_404 = {404: {"description": "Milestone or task not found."}}


def _payload_value(payload, field: str):
    return getattr(payload, field) if field in payload.model_fields_set else milestone_service.UNSET


@router.post(
    "/",
    response_model=MilestoneRecord,
    summary="Create Milestone",
    description="Create a weekly milestone. Mentor/admin only.",
    responses={**_401, **_403},
)
def create_milestone(
    payload: MilestonePayload,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_mentor_or_admin),
):
    return MilestoneRecord(
        **milestone_service.create_milestone(
            db,
            current_user,
            title=payload.title,
            description=payload.description,
            week_number=payload.week_number,
            start_date=payload.start_date,
            due_date=payload.due_date,
            batch_id=payload.batch_id,
            team_id=payload.team_id,
            status=payload.status,
        )
    )


@router.get(
    "/",
    response_model=MilestoneListResponse,
    summary="List Milestones",
    description="List milestones visible to the current user.",
    responses=_401,
)
def list_milestones(
    batch_id: int | None = Query(default=None),
    team_id: int | None = Query(default=None),
    status: str | None = Query(default=None),
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    return MilestoneListResponse(
        milestones=[
            MilestoneRecord(**row)
            for row in milestone_service.list_milestones(
                db, current_user, batch_id=batch_id, team_id=team_id, status=status
            )
        ]
    )


@router.get(
    "/{milestone_id}",
    response_model=MilestoneRecord,
    summary="Get Milestone",
    description="Return a milestone with checklist tasks and progress metrics.",
    responses={**_401, **_404},
)
def get_milestone(
    milestone_id: int,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    return MilestoneRecord(**milestone_service.get_milestone(db, current_user, milestone_id))


@router.put(
    "/{milestone_id}",
    response_model=MilestoneRecord,
    summary="Update Milestone",
    description="Edit milestone details. Mentor/admin only.",
    responses={**_401, **_403, **_404},
)
def update_milestone(
    milestone_id: int,
    payload: MilestoneUpdatePayload,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_mentor_or_admin),
):
    return MilestoneRecord(
        **milestone_service.update_milestone(
            db,
            current_user,
            milestone_id,
            title=_payload_value(payload, "title"),
            description=_payload_value(payload, "description"),
            week_number=_payload_value(payload, "week_number"),
            start_date=_payload_value(payload, "start_date"),
            due_date=_payload_value(payload, "due_date"),
            batch_id=_payload_value(payload, "batch_id"),
            team_id=_payload_value(payload, "team_id"),
            status=_payload_value(payload, "status"),
        )
    )


@router.delete(
    "/{milestone_id}",
    summary="Delete Milestone",
    description="Delete a milestone and its checklist tasks. Mentor/admin only.",
    responses={**_401, **_403, **_404},
)
def delete_milestone(
    milestone_id: int,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_mentor_or_admin),
):
    milestone_service.delete_milestone(db, current_user, milestone_id)
    return {"status": "ok"}


@router.patch(
    "/{milestone_id}/close",
    response_model=MilestoneRecord,
    summary="Close Milestone",
    description="Mark a milestone closed. Mentor/admin only.",
    responses={**_401, **_403, **_404},
)
def close_milestone(
    milestone_id: int,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_mentor_or_admin),
):
    return MilestoneRecord(**milestone_service.close_milestone(db, current_user, milestone_id))


@router.post(
    "/{milestone_id}/tasks",
    response_model=TaskRecord,
    summary="Create Milestone Task",
    description="Add a checklist task to a milestone. Mentor/admin only.",
    responses={**_401, **_403, **_404},
)
def create_task(
    milestone_id: int,
    payload: TaskPayload,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_mentor_or_admin),
):
    return TaskRecord(
        **milestone_service.create_task(
            db,
            current_user,
            milestone_id,
            title=payload.title,
            description=payload.description,
            assigned_to=payload.assigned_to,
            estimated_hours=payload.estimated_hours,
            status=payload.status,
        )
    )


@router.get(
    "/{milestone_id}/tasks",
    response_model=TaskListResponse,
    summary="List Milestone Tasks",
    description="List checklist tasks for a milestone.",
    responses={**_401, **_404},
)
def list_tasks(
    milestone_id: int,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    return TaskListResponse(
        tasks=[TaskRecord(**row) for row in milestone_service.list_tasks(db, current_user, milestone_id)]
    )
