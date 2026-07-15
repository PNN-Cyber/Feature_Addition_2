from pydantic import BaseModel, Field


class CorroborationFlagRecord(BaseModel):
    id: int
    user_id: int
    check_type: str
    related_parameter_key: str = ""
    resolved: bool
    resolution_note: str = ""
    details: str = ""
    created_at: str = ""
    updated_at: str = ""


class ResolveFlagPayload(BaseModel):
    resolution_note: str | None = Field(default=None, description="Optional note explaining the resolution decision.")
