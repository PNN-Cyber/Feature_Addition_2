from typing import Any

from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

# pyrefly: ignore [missing-import]
from app.dependencies import get_current_user, get_db

# pyrefly: ignore [missing-import]
from app.schemas.worklog import (
    WorkLogCreatePayload,
    WorkLogListResponse,
    WorkLogRecord,
    WorkLogUpdatePayload,
)
from internship_activity_tracker.application import worklog_service
from internship_activity_tracker.infrastructure.models import User

router = APIRouter(tags=["WorkLogs"])

_401: dict[int | str, dict[str, Any]] = {401: {"description": "Login required."}}
_403: dict[int | str, dict[str, Any]] = {
    403: {"description": "Intern access required or only draft worklogs can be edited."}
}
_404: dict[int | str, dict[str, Any]] = {404: {"description": "Worklog not found."}}


@router.post(
    "",
    response_model=WorkLogRecord,
    status_code=201,
    summary="Create WorkLog Entry",
    description="Create a worklog entry for a specific calendar date.",
    responses={**_401, **_403, 409: {"description": "A worklog entry already exists for this date."}},
)
def create_worklog(
    payload: WorkLogCreatePayload,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    result = worklog_service.create_worklog(
        db,
        current_user,
        log_date=payload.log_date,
        summary=payload.summary,
        hours_spent=payload.hours_spent,
    )
    return WorkLogRecord(**result)


@router.get(
    "",
    response_model=WorkLogListResponse,
    summary="List My WorkLog Entries",
    description="List all worklog entries for the currently authenticated user.",
    responses=_401,
)
def list_worklogs(
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    results = worklog_service.list_worklogs(db, current_user)
    return WorkLogListResponse(worklogs=[WorkLogRecord(**r) for r in results])


@router.patch(
    "/{worklog_id}",
    response_model=WorkLogRecord,
    summary="Update WorkLog Entry",
    description="Update a worklog entry. Only allowed while status is 'draft'.",
    responses={**_401, **_403, **_404},
)
def update_worklog(
    worklog_id: int,
    payload: WorkLogUpdatePayload,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    result = worklog_service.update_worklog(
        db,
        current_user,
        worklog_id,
        summary=payload.summary,
        hours_spent=payload.hours_spent,
        status=payload.status,
    )
    return WorkLogRecord(**result)


@router.delete(
    "/{worklog_id}",
    status_code=204,
    summary="Delete WorkLog Entry",
    description="Delete a worklog entry. Only allowed while status is 'draft'.",
    responses={**_401, **_403, **_404},
)
def delete_worklog(
    worklog_id: int,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    worklog_service.delete_worklog(db, current_user, worklog_id)
    return


@router.post(
    "/{worklog_id}/self-approve",
    response_model=WorkLogRecord,
    summary="Self-Approve WorkLog Entry",
    description="Self-approve a worklog entry. Only allowed for the intern's own entries, for today or a past date.",
    responses={**_401, **_403, **_404, 409: {"description": "Worklog is already self-approved."}},
)
def self_approve_worklog(
    worklog_id: int,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    result = worklog_service.approve_worklog(db, current_user, worklog_id)
    return WorkLogRecord(**result)
