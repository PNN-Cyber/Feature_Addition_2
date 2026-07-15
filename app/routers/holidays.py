# pyright: reportMissingImports=false, reportUnknownVariableType=false, reportUnknownMemberType=false, reportUnknownArgumentType=false, reportUnknownParameterType=false, reportUntypedFunctionDecorator=false, reportUntypedBaseClass=false, reportCallInDefaultInitializer=false
from fastapi import APIRouter, Depends
from pydantic import BaseModel
from sqlalchemy.orm import Session

# pyrefly: ignore [missing-import]
from app.dependencies import get_current_user, get_db
from internship_activity_tracker.application import holiday_service
from internship_activity_tracker.infrastructure.models import User

router = APIRouter(tags=["Holidays"])


class HolidayCreate(BaseModel):
    date: str
    name: str


@router.get("/")
def list_holidays(db: Session = Depends(get_db)):
    return holiday_service.get_all_holidays(db)


@router.post("/")
def create_holiday(
    payload: HolidayCreate,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    return holiday_service.add_holiday(db, current_user, payload.date, payload.name)


@router.delete("/{holiday_id}")
def delete_holiday(
    holiday_id: int,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    holiday_service.delete_holiday(db, current_user, holiday_id)
    return {"message": "Holiday deleted"}
