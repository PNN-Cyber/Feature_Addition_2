"""
Router for QR-based attendance scanning (#134).

Endpoint used by the internship team (mentor/admin) to scan an intern's
QR code and record a login/logout event against that day's attendance
record. Scanning is witnessed, not self-service by the intern.
"""

from typing import Any

from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

from app.dependencies import get_db, require_mentor_or_admin
from app.schemas.attendance import AttendanceScanRequest, AttendanceScanResponse
from internship_activity_tracker.application import attendance_service
from internship_activity_tracker.infrastructure.models import User

router = APIRouter(tags=["Attendance"])

_401: dict[int | str, dict[str, Any]] = {401: {"description": "Unauthorized"}}


@router.post(
    "/scan",
    summary="Scan Attendance QR",
    description=(
        "Records a login or logout event for the scanned intern against "
        "today's attendance record. Only mentor/admin accounts may perform "
        "a scan — not self-service by the intern."
    ),
    response_model=AttendanceScanResponse,
    response_description="The updated attendance record for today.",
    responses=_401,
)
def scan_attendance(
    payload: AttendanceScanRequest,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_mentor_or_admin),
):
    return attendance_service.record_scan(
        db,
        current_user,
        payload.qr_payload,
        payload.event_type,
    )
