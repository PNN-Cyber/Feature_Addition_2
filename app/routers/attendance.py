from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.orm import Session

# Local imports
from app.dependencies import get_current_user, get_db
from internship_activity_tracker.application.attendance_service import (
    get_attendance_history,
    check_in_attendance,
    check_out_attendance,
    mentor_scan_attendance,
)
from internship_activity_tracker.infrastructure.models import Attendance, User
from internship_activity_tracker.application.serializers import attendance_to_dict

router = APIRouter(prefix="/attendance", tags=["Attendance"])

_401 = {401: {"description": "Corpus login required."}}

@router.get("/history", response_model=list[dict], summary="Attendance History", responses=_401)
def attendance_history(current_user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    records = get_attendance_history(db, current_user.id)
    return [attendance_to_dict(r) for r in records]

@router.post("/checkin", summary="Check‑in via QR", responses=_401)
def checkin(qr_token: str, current_user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    try:
        record = check_in_attendance(db, current_user.id, qr_token)
        return attendance_to_dict(record)
    except Exception as e:
        raise HTTPException(status_code=400, detail=str(e))

@router.post("/checkout", summary="Check‑out", responses=_401)
def checkout(current_user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    try:
        record = check_out_attendance(db, current_user.id)
        return attendance_to_dict(record)
    except Exception as e:
        raise HTTPException(status_code=400, detail=str(e))

@router.post("/mentor-scan", summary="Mentor scans intern QR", responses=_401)
def mentor_scan(qr_token: str, current_user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    # Only mentors allowed – simple role check
    if current_user.role != "mentor":
        raise HTTPException(status_code=403, detail="Only mentors can scan QR codes.")
    try:
        record = mentor_scan_attendance(db, current_user.id, qr_token)
        return attendance_to_dict(record)
    except Exception as e:
        raise HTTPException(status_code=400, detail=str(e))
