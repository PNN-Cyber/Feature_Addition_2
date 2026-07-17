from __future__ import annotations

from typing import Any, Optional

from fastapi import APIRouter, Depends, Query
from sqlalchemy.orm import Session

# pyrefly: ignore [missing-import]
from app.dependencies import get_current_user, get_db, require_admin

# pyrefly: ignore [missing-import]
from app.schemas.leave import (
    HolidayListResponse,
    HolidayPayload,
    HolidayRecord,
    HolidayUpdatePayload,
    LeaveBalanceResponse,
    LeaveRequestListResponse,
    LeaveRequestPayload,
    LeaveRequestRecord,
    LeaveReviewPayload,
)
from internship_activity_tracker.application import leave_service
from internship_activity_tracker.infrastructure.models import User

router = APIRouter(tags=["Leave"])

_401: dict[int | str, dict[str, Any]] = {401: {"description": "Corpus login required."}}
_403: dict[int | str, dict[str, Any]] = {403: {"description": "You do not have access to this resource."}}
_404: dict[int | str, dict[str, Any]] = {404: {"description": "Not found."}}


@router.get(
    "/balance",
    response_model=LeaveBalanceResponse,
    summary="Get My Leave Balance",
    description="Returns the current user's remaining privileged/sick leave balance for the given year (defaults to the current year).",
    responses=_401,
)
def get_my_balance(
    year: Optional[int] = Query(default=None, description="Calendar year.", json_schema_extra={"example": 2026}),
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    return LeaveBalanceResponse(**leave_service.get_leave_balance(db, current_user, year=year))


@router.get(
    "/balance/{user_id}",
    response_model=LeaveBalanceResponse,
    summary="Get Intern's Leave Balance",
    description="Returns a specific intern's leave balance. Mentor (with batch access) or admin only.",
    responses={**_401, **_403, **_404},
)
def get_user_balance(
    user_id: int,
    year: Optional[int] = Query(default=None, json_schema_extra={"example": 2026}),
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    return LeaveBalanceResponse(**leave_service.get_leave_balance(db, current_user, user_id=user_id, year=year))


@router.post(
    "/requests",
    response_model=LeaveRequestRecord,
    summary="Apply For Leave",
    description="Intern applies for privileged or sick leave.",
    responses={**_401, 403: {"description": "Only interns can apply for leave."}},
)
def create_leave_request(
    payload: LeaveRequestPayload,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    return LeaveRequestRecord(
        **leave_service.create_leave_request(
            db,
            current_user,
            leave_type=payload.leave_type,
            start_date=payload.start_date,
            end_date=payload.end_date,
            half_day=payload.half_day,
            reason=payload.reason,
        )
    )


@router.get(
    "/requests",
    response_model=LeaveRequestListResponse,
    summary="List Leave Requests",
    description="Interns see their own requests; mentors see requests from interns in their assigned batches; admins see all.",
    responses=_401,
)
def list_leave_requests(
    status: Optional[str] = Query(default=None, json_schema_extra={"example": "pending"}),
    user_id: Optional[int] = Query(default=None),
    batch_id: Optional[int] = Query(default=None),
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    return LeaveRequestListResponse(
        leave_requests=[
            LeaveRequestRecord(**row)
            for row in leave_service.list_leave_requests(
                db, current_user, status=status, user_id=user_id, batch_id=batch_id
            )
        ]
    )


@router.get(
    "/requests/{leave_id}",
    response_model=LeaveRequestRecord,
    summary="Get Leave Request",
    responses={**_401, **_403, **_404},
)
def get_leave_request(
    leave_id: int,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    return LeaveRequestRecord(**leave_service.get_leave_request(db, current_user, leave_id))


@router.patch(
    "/requests/{leave_id}/review",
    response_model=LeaveRequestRecord,
    summary="Approve Or Reject Leave Request",
    description="Mentor (with batch access) or admin approves/rejects a pending leave request.",
    responses={**_401, **_403, **_404, 409: {"description": "This leave request has already been reviewed."}},
)
def review_leave_request(
    leave_id: int,
    payload: LeaveReviewPayload,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    return LeaveRequestRecord(
        **leave_service.review_leave_request(db, current_user, leave_id, approve=payload.approve)
    )


@router.get(
    "/holidays",
    response_model=HolidayListResponse,
    summary="List Holidays",
    description="Returns the public holiday calendar, optionally filtered by year. Visible to all authenticated users.",
    responses=_401,
)
def list_holidays(
    year: Optional[int] = Query(default=None, json_schema_extra={"example": 2026}),
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    return HolidayListResponse(holidays=[HolidayRecord(**row) for row in leave_service.list_holidays(db, year=year)])


@router.post(
    "/holidays",
    response_model=HolidayRecord,
    summary="Add Holiday",
    description="Admin only.",
    responses={
        **_401,
        403: {"description": "Admin access required."},
        409: {"description": "A holiday already exists on this date."},
    },
)
def create_holiday(
    payload: HolidayPayload,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_admin),
):
    return HolidayRecord(**leave_service.create_holiday(db, current_user, date_str=payload.date, name=payload.name))


@router.patch(
    "/holidays/{holiday_id}",
    response_model=HolidayRecord,
    summary="Edit Holiday",
    description="Admin only.",
    responses={**_401, **_403, **_404},
)
def update_holiday(
    holiday_id: int,
    payload: HolidayUpdatePayload,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_admin),
):
    return HolidayRecord(
        **leave_service.update_holiday(db, current_user, holiday_id, date_str=payload.date, name=payload.name)
    )


@router.delete(
    "/holidays/{holiday_id}",
    summary="Delete Holiday",
    description="Admin only.",
    responses={**_401, **_403, **_404},
)
def delete_holiday(
    holiday_id: int,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_admin),
):
    leave_service.delete_holiday(db, current_user, holiday_id)
    return {"status": "ok"}
