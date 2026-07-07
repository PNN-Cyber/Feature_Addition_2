from __future__ import annotations

from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

from app.dependencies import get_current_user, get_db, require_mentor_or_admin
from app.schemas.milestones import TaskRecord, TaskStatusPayload, TaskUpdatePayload
from internship_activity_tracker.application import milestone_service
from internship_activity_tracker.infrastructure.models import User

router = APIRouter(tags=["Milestones"])

_401 = {401: {"description": "Corpus login required."}}
_403 = {403: {"description": "Mentor/admin access required, or task assignment required for status updates."}}
_404 = {404: {"description": "Task not found."}}


def _payload_value(payload, field: str):
    return getattr(payload, field) if field in payload.model_fields_set else milestone_service.UNSET


@router.put(
    "/{task_id}",
    response_model=TaskRecord,
    summary="Update Task",
    description="Edit a checklist task. Mentor/admin only.",
    responses={**_401, **_403, **_404},
)
def update_task(
    task_id: int,
    payload: TaskUpdatePayload,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_mentor_or_admin),
):
    return TaskRecord(
        **milestone_service.update_task(
            db,
            current_user,
            task_id,
            title=_payload_value(payload, "title"),
            description=_payload_value(payload, "description"),
            assigned_to=_payload_value(payload, "assigned_to"),
            estimated_hours=_payload_value(payload, "estimated_hours"),
            status=_payload_value(payload, "status"),
        )
    )


@router.delete(
    "/{task_id}",
    summary="Delete Task",
    description="Delete a checklist task. Mentor/admin only.",
    responses={**_401, **_403, **_404},
)
def delete_task(
    task_id: int,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_mentor_or_admin),
):
    milestone_service.delete_task(db, current_user, task_id)
    return {"status": "ok"}


@router.patch(
    "/{task_id}/status",
    response_model=TaskRecord,
    summary="Change Task Status",
    description="Change task status. Mentors/admins can update visible tasks; interns can update their assigned tasks.",
    responses={**_401, **_403, **_404},
)
def change_task_status(
    task_id: int,
    payload: TaskStatusPayload,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    return TaskRecord(**milestone_service.change_task_status(db, current_user, task_id, status=payload.status))
