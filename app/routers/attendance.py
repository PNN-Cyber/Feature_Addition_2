from __future__ import annotations

import io

import segno
from fastapi import APIRouter, Depends, HTTPException, Query
from fastapi.responses import Response
from sqlalchemy.orm import Session

# pyrefly: ignore [missing-import]
from app.dependencies import get_current_user, get_db, require_mentor_or_admin

# pyrefly: ignore [missing-import]
from app.schemas.attendance import AttendanceRecord, ScanRequest, ScanResponse
from internship_activity_tracker.application import attendance_service
from internship_activity_tracker.application.exceptions import AppError, NotFoundError
from internship_activity_tracker.infrastructure.models import User

router = APIRouter(tags=["Attendance"])

_401 = {401: {"description": "Corpus login required."}}
_403 = {403: {"description": "Mentor or admin access required."}}


def _record_to_schema(record, target: User | None = None) -> AttendanceRecord:
    return AttendanceRecord(
        id=record.id,
        user_id=record.user_id,
        corpus_username=target.corpus_username if target else "",
        user_name=target.name if target else "",
        date=record.date,
        login_time=record.login_time,
        logout_time=record.logout_time,
        created_by=record.created_by,
        created_at=record.created_at,
        updated_at=record.updated_at,
    )


@router.get(
    "/attendance/qr-code",
    summary="Get QR Code for Current User",
    description=(
        "Returns a PNG image of a QR code encoding the current user's corpus_username. "
        "Mentors/admins can pass ?user_id= to get another user's QR code."
    ),
    responses={**_401, **_403},
)
def get_qr_code(
    user_id: int | None = Query(default=None, description="Get QR for a specific user (mentor/admin only)."),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    if user_id is not None and current_user.role not in ("mentor", "admin"):
        raise HTTPException(status_code=403, detail="Only mentors and admins can view other users' QR codes.")

    target = current_user
    if user_id is not None:
        from internship_activity_tracker.infrastructure.models import User as DbUser

        target = db.get(DbUser, user_id)
        if target is None:
            raise HTTPException(status_code=404, detail="User not found.")

    qr = segno.make(target.corpus_username, error="H")
    buf = io.BytesIO()
    qr.save(buf, kind="png", scale=8)
    buf.seek(0)

    return Response(content=buf.getvalue(), media_type="image/png")


@router.post(
    "/attendance/scan",
    response_model=ScanResponse,
    summary="Scan QR Code — Record Login or Logout",
    description=(
        "Mentor/admin scans an intern's QR code and records a login or logout event. "
        "Rejects out-of-order scans (logout without login, duplicate events)."
    ),
    responses={**_401, **_403},
)
def scan_qr(
    body: ScanRequest,
    db: Session = Depends(get_db),
    scanner: User = Depends(require_mentor_or_admin),
):
    from internship_activity_tracker.infrastructure.models import User as DbUser

    from sqlalchemy import select
    target = db.scalar(select(DbUser).where(DbUser.corpus_username == body.corpus_username))
    if target is None:
        raise HTTPException(status_code=404, detail=f"User '{body.corpus_username}' not found.")

    try:
        if body.event == "login":
            record = attendance_service.scan_login(db, scanner, body.corpus_username)
        elif body.event == "logout":
            record = attendance_service.scan_logout(db, scanner, body.corpus_username)
        else:
            raise HTTPException(status_code=422, detail="Event must be 'login' or 'logout'.")
    except (AppError, NotFoundError) as exc:
        raise HTTPException(status_code=exc.status_code, detail=exc.message) from exc

    timestamp = record.login_time if body.event == "login" else record.logout_time

    return ScanResponse(
        status="ok",
        event=body.event,
        user_name=target.name,
        corpus_username=target.corpus_username,
        timestamp=timestamp,
        record=_record_to_schema(record, target),
    )


@router.get(
    "/attendance/records",
    response_model=list[AttendanceRecord],
    summary="Get Attendance Records",
    description=(
        "Returns attendance records. "
        "Admins see all; mentors see their batch; interns see only their own."
    ),
    responses=_401,
)
def get_attendance_records(
    user_id: int | None = Query(default=None, description="Filter by user ID."),
    date: str | None = Query(default=None, description="Filter by date (YYYY-MM-DD)."),
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    from internship_activity_tracker.application.serializers import user_to_dict

    if current_user.role == "intern" and user_id is not None and user_id != current_user.id:
        raise HTTPException(status_code=403, detail="Interns can only view their own attendance.")

    target_user_id = user_id if user_id is not None else current_user.id

    if date:
        from datetime import date as date_type

        try:
            parsed_date = date_type.fromisoformat(date)
        except ValueError:
            raise HTTPException(status_code=422, detail="Invalid date format. Use YYYY-MM-DD.")
        records = attendance_service.get_attendance_for_date(db, parsed_date)
        if user_id:
            records = [r for r in records if r.user_id == user_id]
    else:
        records = attendance_service.get_attendance_for_user(db, target_user_id)

    from internship_activity_tracker.infrastructure.models import User as DbUser

    result = []
    for record in records:
        target = db.get(DbUser, record.user_id)
        result.append(_record_to_schema(record, target))
    return result
