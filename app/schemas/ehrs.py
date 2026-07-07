from typing import List, Optional

from pydantic import BaseModel, Field


class EHRSLoginPayload(BaseModel):
    phone_number: str = Field(
        ..., description="EHRS registered phone number.", json_schema_extra={"example": "9876543210"}
    )
    password: str = Field(..., description="EHRS account password.", json_schema_extra={"example": "volunteer123"})


class EHRSLoginResponse(BaseModel):
    token: str = Field(..., json_schema_extra={"example": "abc123..."})
    token_type: str = Field(default="bearer", json_schema_extra={"example": "bearer"})


class VolunteerBadge(BaseModel):
    name: str = Field(..., json_schema_extra={"example": "Camp Leader"})
    description: str = Field(default="", json_schema_extra={"example": "Helped lead a medical camp."})
    issued_at: str = Field(default="", json_schema_extra={"example": "2026-06-15"})


class CampParticipation(BaseModel):
    camp_id: int
    camp_name: str = ""
    camp_date: str = ""
    camp_location: str = ""
    role: str = ""
    login_time: Optional[str] = None
    logout_time: Optional[str] = None
    attendance_status: str = ""
    signup_status: str = ""


class VolunteerParticipationResponse(BaseModel):
    volunteer_name: str
    volunteer_email: str = ""
    volunteer_phone: str = ""
    badges: List[VolunteerBadge] = Field(default_factory=list)
    camps: List[CampParticipation] = Field(default_factory=list)
