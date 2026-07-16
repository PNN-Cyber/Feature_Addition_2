from typing import Optional
from uuid import UUID

from pydantic import BaseModel, Field

# pyrefly: ignore [missing-import]
from app.schemas.roster import UserRecord


class CorpusLoginRequest(BaseModel):
    phone: str = Field(..., description="Registered phone number.", json_schema_extra={"example": "9999999999"})
    password: str = Field(..., description="Corpus account password.", json_schema_extra={"example": "yourpassword"})


class CorpusProfile(BaseModel):
    corpus_username: str = Field(..., json_schema_extra={"example": "alice123"})
    name: str = Field(..., json_schema_extra={"example": "Alice"})
    email: str = Field(default="", json_schema_extra={"example": "alice@example.com"})
    institution_id: UUID | None = Field(
        default=None, json_schema_extra={"example": "3b2a1c5e-7d4f-4e8a-9b1c-2d3e4f5a6b7c"}
    )
    institution_name: str = Field(default="", json_schema_extra={"example": "ICFAI University"})


class CorpusLoginResponse(BaseModel):
    access_token: str = Field(
        ...,
        description="JWT token to use for authenticated requests.",
        json_schema_extra={"example": "eyJhbGci..."},
    )
    token_type: str = Field(default="bearer", json_schema_extra={"example": "bearer"})
    user_id: str = Field(default="", json_schema_extra={"example": "42"})
    username: str = Field(..., json_schema_extra={"example": "alice123"})
    phone: str = Field(default="", json_schema_extra={"example": "9999999999"})
    roles: list[str] = Field(default_factory=list, json_schema_extra={"example": ["intern"]})
    profile: CorpusProfile


class SessionResponse(BaseModel):
    authenticated: bool = Field(default=False, description="True if Corpus login is active.")
    gitlab_connected: bool = Field(default=False, description="True if a GitLab token is stored in the session.")
    needs_profile_setup: bool = Field(default=False, description="True if the user has not completed their profile.")
    needs_batch_selection: bool = Field(default=False, description="True if the user has not joined a batch yet.")
    user: Optional[UserRecord] = Field(
        default=None, description="The logged-in user's full profile, or null if not authenticated."
    )
