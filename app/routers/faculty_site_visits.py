from fastapi import APIRouter, Depends, Query, status
from sqlalchemy.orm import Session

# pyrefly: ignore [missing-import]
from app.dependencies import get_current_user, get_db

# pyrefly: ignore [missing-import]
from app.schemas.faculty_site_visits import (
    FacultySiteVisitCreatePayload,
    FacultySiteVisitListResponse,
    FacultySiteVisitRecord,
)
from internship_activity_tracker.application import faculty_site_visit_service
from internship_activity_tracker.infrastructure.models import User

router = APIRouter(tags=["Faculty Site Visits"])

_401 = {401: {"description": "Login required."}}
_403 = {403: {"description": "Permission denied."}}
_404 = {404: {"description": "Intern or visit not found."}}


@router.post(
    "",
    response_model=FacultySiteVisitRecord,
    status_code=status.HTTP_201_CREATED,
    summary="Log Faculty Site Visit",
    description="Log a faculty mentor site visit/check-in for an assigned intern.",
    responses={**_401, **_403, **_404, 409: {"description": "Invalid intern."}},
)
def log_visit(
    payload: FacultySiteVisitCreatePayload,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    result = faculty_site_visit_service.log_visit(
        db,
        current_user,
        user_id=payload.user_id,
        visit_date=payload.visit_date,
        intern_present=payload.intern_present,
        prior_intimation_given=payload.prior_intimation_given,
        remarks=payload.remarks,
    )
    return FacultySiteVisitRecord(**result)


@router.get(
    "",
    response_model=FacultySiteVisitListResponse,
    summary="List Faculty Site Visits",
    description="Admins see all visits, faculty mentors see visits they logged, and interns see their own visits.",
    responses={**_401, **_403},
)
def list_visits(
    flagged_only: bool = Query(default=False, description="Return only flagged absence records."),
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    visits = faculty_site_visit_service.list_visits(db, current_user, flagged_only=flagged_only)
    return FacultySiteVisitListResponse(visits=[FacultySiteVisitRecord(**visit) for visit in visits])


@router.get(
    "/flagged",
    response_model=FacultySiteVisitListResponse,
    summary="List Flagged Faculty Site Visits",
    description="Admin/incharge view of unexplained absences flagged during faculty site visits.",
    responses={**_401, **_403},
)
def list_flagged_visits(
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    visits = faculty_site_visit_service.list_visits(db, current_user, flagged_only=True)
    return FacultySiteVisitListResponse(visits=[FacultySiteVisitRecord(**visit) for visit in visits])


@router.get(
    "/interns/{user_id}",
    response_model=FacultySiteVisitListResponse,
    summary="List Visits For Intern",
    description="Read-only visit history for an intern. Interns can only read their own history.",
    responses={**_401, **_403, **_404},
)
def list_intern_visits(
    user_id: int,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    visits = faculty_site_visit_service.list_intern_visits(db, current_user, user_id)
    return FacultySiteVisitListResponse(visits=[FacultySiteVisitRecord(**visit) for visit in visits])


@router.get(
    "/me",
    response_model=FacultySiteVisitListResponse,
    summary="List My Faculty Site Visits",
    description="Intern read-only endpoint for the current user's visit records.",
    responses={**_401, **_403},
)
def list_my_visits(
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    visits = faculty_site_visit_service.list_intern_visits(db, current_user, current_user.id)
    return FacultySiteVisitListResponse(visits=[FacultySiteVisitRecord(**visit) for visit in visits])
