from typing import Optional

from pydantic import BaseModel, Field

# pyrefly: ignore [missing-import]
from app.schemas.roster import UserRecord


class CorpusLoginRequest(BaseModel):
    # pyrefly: ignore [no-matching-overload]
    phone: str = Field(..., description="Registered phone number.", example="9999999999")
    # pyrefly: ignore [no-matching-overload]
    password: str = Field(..., description="Corpus account password.", example="yourpassword")


class CorpusProfile(BaseModel):
    # pyrefly: ignore [no-matching-overload]
    corpus_username: str = Field(..., example="alice123")
    # pyrefly: ignore [no-matching-overload]
    name: str = Field(..., example="Alice")
    # pyrefly: ignore [no-matching-overload]
    email: str = Field(default="", example="alice@example.com")
    # pyrefly: ignore [no-matching-overload]
    institution_id: str = Field(default="", example="INST001")
    # pyrefly: ignore [no-matching-overload]
    institution_name: str = Field(default="", example="ICFAI University")


class CorpusLoginResponse(BaseModel):
    # pyrefly: ignore [no-matching-overload]
    access_token: str = Field(..., description="JWT token to use for authenticated requests.", example="eyJhbGci...")
    # pyrefly: ignore [no-matching-overload]
    token_type: str = Field(default="bearer", example="bearer")
    # pyrefly: ignore [no-matching-overload]
    user_id: str = Field(default="", example="42")
    # pyrefly: ignore [no-matching-overload]
    username: str = Field(..., example="alice123")
    # pyrefly: ignore [no-matching-overload]
    phone: str = Field(default="", example="9999999999")
    # pyrefly: ignore [no-matching-overload]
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
