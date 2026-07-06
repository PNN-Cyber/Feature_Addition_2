from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.orm import Session

# pyrefly: ignore [missing-import]
from app.dependencies import get_current_user, get_db

# pyrefly: ignore [missing-import]
from app.schemas.volunteering import VolunteeringCreate, VolunteeringResponse, VolunteeringUpdate
from internship_activity_tracker.application import volunteering_service
from internship_activity_tracker.application.exceptions import ForbiddenError, NotFoundError
from internship_activity_tracker.infrastructure.models import User

router = APIRouter(tags=["Volunteering"])


@router.post("", response_model=VolunteeringResponse, status_code=status.HTTP_201_CREATED)
def add_volunteering(
    payload: VolunteeringCreate,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """Add a new volunteering entry to the current user's profile."""
    return volunteering_service.create_volunteering(db, user.id, payload)


@router.put("/{entry_id}", response_model=VolunteeringResponse)
def edit_volunteering(
    entry_id: int,
    payload: VolunteeringUpdate,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """Edit an existing volunteering entry."""
    try:
        return volunteering_service.update_volunteering(db, user.id, entry_id, payload)
    except NotFoundError as e:
        raise HTTPException(status_code=404, detail=str(e))
    except ForbiddenError as e:
        raise HTTPException(status_code=403, detail=str(e))


@router.delete("/{entry_id}", status_code=status.HTTP_204_NO_CONTENT)
def remove_volunteering(
    entry_id: int,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """Delete a volunteering entry."""
    try:
        volunteering_service.delete_volunteering(db, user.id, entry_id)
    except NotFoundError as e:
        raise HTTPException(status_code=404, detail=str(e))
    except ForbiddenError as e:
        raise HTTPException(status_code=403, detail=str(e))
