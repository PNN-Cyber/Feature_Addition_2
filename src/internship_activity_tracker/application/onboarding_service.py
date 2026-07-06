from __future__ import annotations

from typing import List, Optional

from sqlalchemy import select
from sqlalchemy.orm import Session

from internship_activity_tracker.application.access import require_admin, require_role
from internship_activity_tracker.application.exceptions import ConflictError, ForbiddenError, NotFoundError
from internship_activity_tracker.infrastructure.models import (
    OnboardingChecklistCompletion,
    OnboardingChecklistItem,
    User,
)


def create_checklist_item(
    session: Session,
    actor: User,
    *,
    category: str,
    title: str,
    description: Optional[str],
    display_order: int,
    active: bool,
) -> OnboardingChecklistItem:
    require_admin(actor)
    item = OnboardingChecklistItem(
        category=category.strip(),
        title=title.strip(),
        description=description.strip() if description else None,
        display_order=display_order,
        active=active,
    )
    session.add(item)
    session.flush()
    return item


def list_checklist_items(session: Session, actor: User, active_only: bool = True) -> List[OnboardingChecklistItem]:
    query = select(OnboardingChecklistItem).order_by(OnboardingChecklistItem.display_order, OnboardingChecklistItem.id)
    if active_only:
        query = query.where(OnboardingChecklistItem.active.is_(True))
    return list(session.scalars(query).all())


def update_checklist_item(
    session: Session,
    actor: User,
    item_id: int,
    *,
    category: Optional[str] = None,
    title: Optional[str] = None,
    description: Optional[str] = None,
    display_order: Optional[int] = None,
    active: Optional[bool] = None,
) -> OnboardingChecklistItem:
    require_admin(actor)
    item = session.get(OnboardingChecklistItem, item_id)
    if item is None:
        raise NotFoundError("Checklist item not found.")

    if category is not None:
        item.category = category.strip()
    if title is not None:
        item.title = title.strip()
    if description is not None:
        item.description = description.strip() if description else None
    if display_order is not None:
        item.display_order = display_order
    if active is not None:
        item.active = active

    session.flush()
    return item


def mark_item_complete(
    session: Session, actor: User, item_id: int, note: Optional[str] = None
) -> OnboardingChecklistCompletion:
    require_role(actor, "intern")
    item = session.get(OnboardingChecklistItem, item_id)
    if item is None:
        raise NotFoundError("Checklist item not found.")
    if not item.active:
        raise ConflictError("Cannot complete an inactive checklist item.")

    completion = session.scalar(
        select(OnboardingChecklistCompletion).where(
            OnboardingChecklistCompletion.user_id == actor.id,
            OnboardingChecklistCompletion.item_id == item_id,
        )
    )
    if completion is not None:
        if note is not None:
            completion.note = note.strip() if note else None
            session.flush()
        return completion

    from datetime import datetime

    completion = OnboardingChecklistCompletion(
        user_id=actor.id,
        item_id=item_id,
        completed_at=datetime.utcnow(),
        note=note.strip() if note else None,
    )
    session.add(completion)
    session.flush()
    return completion


def get_intern_progress(session: Session, actor: User, target_user_id: int) -> dict:
    target_user = session.get(User, target_user_id)
    if target_user is None:
        raise NotFoundError("User not found.")

    # RBAC: Interns can only see their own progress. Admins can see all. Mentors can see their assigned batches.
    if actor.role == "intern" and actor.id != target_user_id:
        raise ForbiddenError("You can only view your own onboarding progress.")
    elif actor.role == "mentor":
        # Check if mentor has access to target_user's batch
        if target_user.batch_id is None:
            raise ForbiddenError("User is not in a batch.")
        allowed_batches = {assignment.batch_id for assignment in actor.mentor_batches}
        if target_user.batch_id not in allowed_batches:
            raise ForbiddenError("You do not have access to this user's batch.")

    items = list_checklist_items(session, actor, active_only=True)
    completions = session.scalars(
        select(OnboardingChecklistCompletion).where(OnboardingChecklistCompletion.user_id == target_user_id)
    ).all()
    completion_map = {c.item_id: c for c in completions}

    total_items = len(items)
    completed_items = sum(1 for item in items if item.id in completion_map)
    percent_complete = int((completed_items / total_items * 100)) if total_items > 0 else 100

    item_statuses = []
    for item in items:
        c = completion_map.get(item.id)
        item_statuses.append(
            {
                "item": {
                    "id": item.id,
                    "category": item.category,
                    "title": item.title,
                    "description": item.description,
                    "display_order": item.display_order,
                    "active": item.active,
                },
                "completed": c is not None,
                "completed_at": c.completed_at if c else None,
                "note": c.note if c else None,
            }
        )

    return {
        "user_id": target_user_id,
        "percent_complete": percent_complete,
        "items": item_statuses,
    }
