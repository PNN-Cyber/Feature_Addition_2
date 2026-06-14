from typing import Optional

from pydantic import BaseModel, Field

from app.schemas.roster import UserRecord


class CorpusLoginRequest(BaseModel):
    phone: str = Field(..., description="Registered phone number.", example="9999999999")
    password: str = Field(..., description="Corpus account password.", example="yourpassword")


class CorpusProfile(BaseModel):
    corpus_username: str = Field(..., example="alice123")
    name: str = Field(..., example="Alice")
    email: str = Field(default="", example="alice@example.com")
    institution_id: str = Field(default="", example="INST001")
    institution_name: str = Field(default="", example="ICFAI University")


class CorpusLoginResponse(BaseModel):
    access_token: str = Field(..., description="JWT token to use for authenticated requests.", example="eyJhbGci...")
    token_type: str = Field(default="bearer", example="bearer")
    user_id: str = Field(default="", example="42")
    username: str = Field(..., example="alice123")
    phone: str = Field(default="", example="9999999999")
    roles: list[str] = Field(default_factory=list, example=["intern"])
    profile: CorpusProfile


class SessionResponse(BaseModel):
    authenticated: bool = Field(default=False, description="True if Corpus login is active.")
    gitlab_connected: bool = Field(default=False, description="True if a GitLab token is stored in the session.")
    needs_profile_setup: bool = Field(default=False, description="True if the user has not completed their profile.")
    needs_batch_selection: bool = Field(default=False, description="True if the user has not joined a batch yet.")
    user: Optional[UserRecord] = Field(
        default=None, description="The logged-in user's full profile, or null if not authenticated."
    )
