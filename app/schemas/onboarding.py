from datetime import datetime
from typing import List, Optional

from pydantic import BaseModel, Field


class ChecklistItemCreate(BaseModel):
    category: str = Field(..., max_length=50)
    title: str = Field(..., max_length=200)
    description: Optional[str] = None
    display_order: int = 0
    active: bool = True


class ChecklistItemUpdate(BaseModel):
    category: Optional[str] = Field(None, max_length=50)
    title: Optional[str] = Field(None, max_length=200)
    description: Optional[str] = None
    display_order: Optional[int] = None
    active: Optional[bool] = None


class ChecklistItemResponse(BaseModel):
    id: int
    category: str
    title: str
    description: Optional[str]
    display_order: int
    active: bool

    class Config:
        from_attributes = True


class ChecklistCompletionRequest(BaseModel):
    note: Optional[str] = None


class ChecklistCompletionResponse(BaseModel):
    id: int
    user_id: int
    item_id: int
    completed_at: datetime
    note: Optional[str]

    class Config:
        from_attributes = True


class ChecklistItemStatus(BaseModel):
    item: ChecklistItemResponse
    completed: bool
    completed_at: Optional[datetime] = None
    note: Optional[str] = None


class OnboardingProgressResponse(BaseModel):
    user_id: int
    percent_complete: int
    items: List[ChecklistItemStatus]
