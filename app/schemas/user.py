"""
User schemas for API requests and responses.
"""

from typing import Optional

from pydantic import BaseModel


class UserBase(BaseModel):
    """Base user schema."""

    name: str
    corpus_username: str
    email: Optional[str] = None
    role: str = "intern"
    batch_id: Optional[int] = None
    team_id: Optional[int] = None


class UserCreate(UserBase):
    """Schema for creating a user."""

    pass


class UserUpdate(BaseModel):
    """Schema for updating a user."""

    name: Optional[str] = None
    email: Optional[str] = None
    role: Optional[str] = None
    batch_id: Optional[int] = None
    team_id: Optional[int] = None
    gitlab_username: Optional[str] = None
    global_username: Optional[str] = None
    global_email: Optional[str] = None
    date_of_joining: Optional[str] = None


class UserResponse(UserBase):
    """Schema for user response."""

    id: int
    gitlab_username: Optional[str] = None
    global_username: Optional[str] = None
    global_email: Optional[str] = None
    date_of_joining: Optional[str] = None
    institution_id: Optional[str] = None
    institution_name: Optional[str] = None

    class Config:
        from_attributes = True


# Add this - the class that hackathons.py is trying to import
class User(UserBase):
    """User schema for hackathon routes."""

    id: int
    gitlab_username: Optional[str] = None
    global_username: Optional[str] = None
    global_email: Optional[str] = None
    date_of_joining: Optional[str] = None
    institution_id: Optional[str] = None
    institution_name: Optional[str] = None

    class Config:
        from_attributes = True
