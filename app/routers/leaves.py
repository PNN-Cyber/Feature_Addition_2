# pyright: reportMissingImports=false, reportUnknownVariableType=false, reportUnknownMemberType=false, reportUnknownArgumentType=false, reportUnknownParameterType=false, reportUntypedFunctionDecorator=false, reportUntypedBaseClass=false, reportCallInDefaultInitializer=false
from fastapi import APIRouter, Depends
from pydantic import BaseModel
from sqlalchemy.orm import Session

# pyrefly: ignore [missing-import]
from app.dependencies import get_current_user, get_db
from internship_activity_tracker.application import leave_service
from internship_activity_tracker.infrastructure.models import User

router = APIRouter(tags=["Leaves"])


class LeaveApply(BaseModel):
    start_date: str
    end_date: str
    reason: str


class LeaveReview(BaseModel):
    status: str


@router.get("/balance")
def get_balance(
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    return leave_service.get_leave_balance(db, current_user)


@router.post("/apply")
def apply_leave(
    payload: LeaveApply,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    return leave_service.apply_for_leave(db, current_user, payload.start_date, payload.end_date, payload.reason)


@router.patch("/{leave_id}/review")
def review_leave(
    leave_id: int,
    payload: LeaveReview,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    return leave_service.review_leave(db, current_user, leave_id, payload.status)
