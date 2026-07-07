from datetime import datetime
from pydantic import BaseModel

class AttendanceRecord(BaseModel):
    id: int
    user_id: int
    login_time: datetime
    logout_time: datetime | None = None
    date: str

    class Config:
        orm_mode = True
