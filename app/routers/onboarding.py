from typing import List

from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

from app.dependencies import get_current_user, get_db
from app.schemas.onboarding import (
    ChecklistCompletionRequest,
    ChecklistCompletionResponse,
    ChecklistItemCreate,
    ChecklistItemResponse,
    ChecklistItemUpdate,
    OnboardingProgressResponse,
)
from internship_activity_tracker.application import onboarding_service
from internship_activity_tracker.infrastructure.models import User

router = APIRouter(tags=["Onboarding"])


@router.post("/items", response_model=ChecklistItemResponse)
def create_checklist_item(
    payload: ChecklistItemCreate,
    actor: User = Depends(get_current_user),
    session: Session = Depends(get_db),
):
    """
    Create a new onboarding checklist item (Admin only).
    """
    return onboarding_service.create_checklist_item(
        session,
        actor,
        category=payload.category,
        title=payload.title,
        description=payload.description,
        display_order=payload.display_order,
        active=payload.active,
    )


@router.get("/items", response_model=List[ChecklistItemResponse])
def list_checklist_items(
    active_only: bool = True,
    actor: User = Depends(get_current_user),
    session: Session = Depends(get_db),
):
    """
    List onboarding checklist items.
    """
    return onboarding_service.list_checklist_items(session, actor, active_only=active_only)


@router.patch("/items/{item_id}", response_model=ChecklistItemResponse)
def update_checklist_item(
    item_id: int,
    payload: ChecklistItemUpdate,
    actor: User = Depends(get_current_user),
    session: Session = Depends(get_db),
):
    """
    Update an existing onboarding checklist item (Admin only).
    """
    return onboarding_service.update_checklist_item(
        session,
        actor,
        item_id,
        category=payload.category,
        title=payload.title,
        description=payload.description,
        display_order=payload.display_order,
        active=payload.active,
    )


@router.post("/completions/{item_id}", response_model=ChecklistCompletionResponse)
def mark_item_complete(
    item_id: int,
    payload: ChecklistCompletionRequest,
    actor: User = Depends(get_current_user),
    session: Session = Depends(get_db),
):
    """
    Mark an onboarding checklist item as complete (Intern only).
    """
    return onboarding_service.mark_item_complete(session, actor, item_id, note=payload.note)


@router.get("/progress/{user_id}", response_model=OnboardingProgressResponse)
def get_intern_progress(
    user_id: int,
    actor: User = Depends(get_current_user),
    session: Session = Depends(get_db),
):
    """
    Get the onboarding progress of a specific intern.
    Accessible by the intern themselves, their mentor, and admins.
    """
    return onboarding_service.get_intern_progress(session, actor, user_id)
