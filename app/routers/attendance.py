from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

from app.dependencies import get_current_user, get_db
from app.schemas.attendance import AttendanceRecord
from app.schemas.attendance_request import AttendanceCheckInOut
from internship_activity_tracker.services.attendance_service import check_in, check_out

router = APIRouter(tags=["Attendance"])

@router.post("/attendance/checkin", response_model=AttendanceRecord, summary="Check‑in attendance via QR")
def attendance_check_in(payload: AttendanceCheckInOut, db: Session = Depends(get_db), current_user: User = Depends(get_current_user)):
    # The internship team performs this action; ensure they have appropriate role if needed
    record = check_in(db, payload.corpus_username)
    return record

@router.post("/attendance/checkout", response_model=AttendanceRecord, summary="Check‑out attendance via QR")
def attendance_check_out(payload: AttendanceCheckInOut, db: Session = Depends(get_db), current_user: User = Depends(get_current_user)):
    record = check_out(db, payload.corpus_username)
    return record
