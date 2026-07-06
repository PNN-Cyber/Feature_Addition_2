"""Intern-owned daily worklog routes — CRUD (#52) and self-approval (#53)."""

from datetime import date

from fastapi import APIRouter, Depends, Query
from sqlalchemy.orm import Session

# pyrefly: ignore [missing-import]
from app.dependencies import get_current_user, get_db

# pyrefly: ignore [missing-import]
from app.schemas.worklog import WorkLogListResponse, WorkLogRecord, WorkLogUpsertPayload
from internship_activity_tracker.application import worklog_service
from internship_activity_tracker.infrastructure.models import User

router = APIRouter(tags=["Worklogs"])

_401 = {401: {"description": "Corpus login required."}}
_404 = {404: {"description": "No worklog entry for that date."}}
_409 = {409: {"description": "Future date, empty summary, or entry already self-approved."}}


@router.get(
    "",
    response_model=WorkLogListResponse,
    summary="List My Worklogs",
    description="Lists the logged-in intern's own worklog entries, optionally filtered by date range.",
    response_description="List of worklog entries, newest first.",
    # pyrefly: ignore [bad-argument-type]
    responses=_401,
)
def list_my_worklogs(
    start_date: date | None = Query(default=None, description="Inclusive start of the date range."),
    end_date: date | None = Query(default=None, description="Inclusive end of the date range."),
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    rows = worklog_service.list_my_worklogs(db, current_user, start_date=start_date, end_date=end_date)
    return WorkLogListResponse(worklogs=[WorkLogRecord(**row) for row in rows])


@router.get(
    "/{log_date}",
    response_model=WorkLogRecord,
    summary="Get My Worklog For A Date",
    description="Returns the logged-in intern's own worklog entry for a specific calendar date.",
    response_description="The worklog entry.",
    # pyrefly: ignore [bad-argument-type]
    responses={**_401, **_404},
)
def get_my_worklog(log_date: date, db: Session = Depends(get_db), current_user: User = Depends(get_current_user)):
    return WorkLogRecord(**worklog_service.get_my_worklog(db, current_user, log_date))


@router.put(
    "/{log_date}",
    response_model=WorkLogRecord,
    summary="Submit/Edit Today's (or a past day's) Log",
    description=(
        "Create or update the intern's own worklog entry for a date — never a future date. "
        "One entry per (user, date). Edits are blocked once the entry is self-approved."
    ),
    response_description="The created or updated worklog entry.",
    # pyrefly: ignore [bad-argument-type]
    responses={**_401, **_409},
)
def upsert_my_worklog(
    log_date: date,
    payload: WorkLogUpsertPayload,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    result = worklog_service.create_or_update_my_worklog(
        db, current_user, log_date, payload.summary, payload.hours_spent
    )
    return WorkLogRecord(**result)


@router.delete(
    "/{log_date}",
    summary="Delete My Worklog For A Date",
    description="Deletes the intern's own worklog entry for a date. Blocked once the entry is self-approved.",
    response_description="Status ok.",
    # pyrefly: ignore [bad-argument-type]
    responses={**_401, **_404, **_409},
)
def delete_my_worklog(log_date: date, db: Session = Depends(get_db), current_user: User = Depends(get_current_user)):
    worklog_service.delete_my_worklog(db, current_user, log_date)
    return {"status": "ok"}


@router.post(
    "/{log_date}/self-approve",
    response_model=WorkLogRecord,
    summary="Self-Approve My Log",
    description=(
        "Locks in the intern's own worklog entry for a date as the record the weekly approvers will act on. "
        "Never a future date. Rejected if the entry doesn't exist yet or is already self-approved. "
        "One-directional — re-opening a self-approved entry is out of scope."
    ),
    response_description="The self-approved worklog entry.",
    # pyrefly: ignore [bad-argument-type]
    responses={**_401, **_404, **_409},
)
def self_approve_my_worklog(
    log_date: date, db: Session = Depends(get_db), current_user: User = Depends(get_current_user)
):
    return WorkLogRecord(**worklog_service.self_approve_my_worklog(db, current_user, log_date))
