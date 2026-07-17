from __future__ import annotations

from datetime import date

from fastapi import APIRouter, Depends, Query
from sqlalchemy.orm import Session

# pyrefly: ignore [missing-import]
from app.dependencies import get_current_user, get_db

# pyrefly: ignore [missing-import]
from app.schemas.attendance import (
    AttendanceListResponse,
    CheckInResponse,
    CheckOutResponse,
    LunchEndResponse,
    LunchStartResponse,
    QRCodeResponse,
    UserAttendanceListResponse,
)
from internship_activity_tracker.application import attendance_service
from internship_activity_tracker.infrastructure.models import User

router = APIRouter(tags=["Attendance"])

_401 = {401: {"description": "Corpus login required."}}


@router.post(
    "/check-in/{user_id}",
    response_model=CheckInResponse,
    summary="Check In Intern",
    description=(
        "Record check-in (login_time) for an intern. "
        "The internship team scans the intern's QR code and calls this endpoint. "
        "Only mentors and admins can perform check-ins. "
        "Returns an error if the intern is already checked in today."
    ),
    responses={
        **_401,
        403: {"description": "Not authorized."},
        409: {"description": "Already checked in today."},
    },
)
def check_in(
    user_id: int,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    return attendance_service.check_in(db, current_user, user_id)


@router.post(
    "/check-out/{user_id}",
    response_model=CheckOutResponse,
    summary="Check Out Intern",
    description=(
        "Record check-out (logout_time) for an intern. "
        "The internship team scans the intern's QR code and calls this endpoint. "
        "Only mentors and admins can perform check-outs. "
        "Returns an error if the intern has not checked in or is already checked out."
    ),
    responses={
        **_401,
        403: {"description": "Not authorized."},
        409: {"description": "Not checked in or already checked out."},
    },
)
def check_out(
    user_id: int,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    return attendance_service.check_out(db, current_user, user_id)


@router.post(
    "/lunch-start/{user_id}",
    response_model=LunchStartResponse,
    summary="Start Lunch Break",
    description=(
        "Record lunch break start for an intern. "
        "The internship team scans the intern's QR code. "
        "Only mentors and admins can perform this action."
    ),
    responses={
        **_401,
        403: {"description": "Not authorized."},
        409: {"description": "Invalid lunch start."},
    },
)
def lunch_start(
    user_id: int,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    return attendance_service.lunch_start(db, current_user, user_id)


@router.post(
    "/lunch-end/{user_id}",
    response_model=LunchEndResponse,
    summary="End Lunch Break",
    description=(
        "Record lunch break end for an intern. "
        "The internship team scans the intern's QR code. "
        "Only mentors and admins can perform this action."
    ),
    responses={
        **_401,
        403: {"description": "Not authorized."},
        409: {"description": "Invalid lunch end."},
    },
)
def lunch_end(
    user_id: int,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    return attendance_service.lunch_end(db, current_user, user_id)


@router.get(
    "/today",
    response_model=AttendanceListResponse,
    summary="Today's Attendance",
    description=(
        "Returns attendance records for today. "
        "Interns see only their own record. "
        "Mentors see records for their assigned batches. "
        "Admins see all records."
    ),
    # pyrefly: ignore [bad-argument-type]
    responses=_401,
)
def get_today_attendance(
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    return attendance_service.get_today_attendance(db, current_user)


@router.get(
    "/user/{user_id}",
    response_model=UserAttendanceListResponse,
    summary="User Attendance History",
    description=(
        "Returns attendance history for a specific user. "
        "Interns can only view their own history. "
        "Mentors and admins can view any user in their scope."
    ),
    responses={
        **_401,
        403: {"description": "Not authorized."},
    },
)
def get_user_attendance(
    user_id: int,
    start: date | None = Query(
        default=None,
        description="Start date (YYYY-MM-DD).",
    ),
    end: date | None = Query(
        default=None,
        description="End date (YYYY-MM-DD).",
    ),
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    return attendance_service.get_user_attendance(
        db,
        current_user,
        user_id,
        start_date=start,
        end_date=end,
    )


@router.get(
    "/batch/{batch_id}",
    response_model=AttendanceListResponse,
    summary="Batch Attendance",
    description=(
        "Returns attendance records for an entire batch on a given date. "
        "Defaults to today if no date is specified. "
        "Mentor/admin only."
    ),
    responses={
        **_401,
        403: {"description": "Not authorized."},
    },
)
def get_batch_attendance(
    batch_id: int,
    attendance_date: date | None = Query(
        default=None,
        alias="date",
        description="Date (YYYY-MM-DD). Defaults to today.",
    ),
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    return attendance_service.get_batch_attendance(
        db,
        current_user,
        batch_id,
        attendance_date=attendance_date,
    )


@router.get(
    "/qr/{user_id}",
    response_model=QRCodeResponse,
    summary="Get QR Payload",
    description=(
        "Returns the QR code payload data (user_id and corpus_username) "
        "for an intern. Used by the frontend to generate QR codes for "
        "attendance scanning. Interns can only get their own QR data; "
        "mentors/admins can get anyone's."
    ),
    # pyrefly: ignore [bad-argument-type]
    responses=_401,
)
def get_qr_payload(
    user_id: int,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    return attendance_service.get_qr_payload(db, current_user, user_id)


@router.post(
    "/scan/{user_id}",
    response_model=CheckInResponse | CheckOutResponse | LunchStartResponse | LunchEndResponse,
    summary="Scan QR Code for Attendance Event",
    description=(
        "Record an attendance event (login, lunch_start, lunch_end, logout) for an intern. "
        "The internship team scans the intern's QR code and calls this endpoint with the event type. "
        "Only mentors and admins can perform this action. "
        "Validates sequencing rules: lunch_start must fall after login and before logout; "
        "lunch_end must fall after lunch_start and before logout."
    ),
    responses={
        **_401,
        403: {"description": "Not authorized."},
        409: {"description": "Conflict or validation error (e.g. out-of-order timestamps)."},
    },
)
def scan(
    user_id: int,
    event_type: str = Query(..., description="Event type: login, lunch_start, lunch_end, or logout"),
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    return attendance_service.scan(db, current_user, user_id, event_type)
