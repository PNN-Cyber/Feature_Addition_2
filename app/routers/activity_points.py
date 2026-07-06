from typing import Any

from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

# pyrefly: ignore [missing-import]
from app.dependencies import get_current_user, get_db

# pyrefly: ignore [missing-import]
from app.schemas.activity_points import (
    ActivityPointEntryListResponse,
    ActivityPointEntryPayload,
    ActivityPointEntryRecord,
    ActivityPointReportResponse,
    EvaluateActivityPointEntryPayload,
    NBAGraduateAttributeListResponse,
    TagActivityPointEntryPayload,
)
from internship_activity_tracker.application import activity_point_service
from internship_activity_tracker.infrastructure.models import User

router = APIRouter(tags=["Activity Points"])

_401: dict[int | str, dict[str, Any]] = {401: {"description": "Corpus login required."}}


@router.get(
    "",
    response_model=ActivityPointEntryListResponse,
    summary="List My Activity Point Entries",
    description="Returns the logged-in intern's activity point entries.",
    responses=_401,
)
def list_activity_point_entries(db: Session = Depends(get_db), current_user: User = Depends(get_current_user)):
    entries = activity_point_service.list_my_activity_point_entries(db, current_user)
    return ActivityPointEntryListResponse(entries=entries)


@router.post(
    "",
    response_model=ActivityPointEntryRecord,
    summary="Create Activity Point Entry",
    description=(
        "Create a new Activity Point Programme entry. "
        "Interns provide an activity key, duration, and evidence description."
    ),
    responses={**_401},
)
def create_activity_point_entry(
    payload: ActivityPointEntryPayload,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    return ActivityPointEntryRecord(
        **activity_point_service.create_activity_point_entry(db, current_user, payload.model_dump())
    )


@router.patch(
    "/{entry_id}/evaluate",
    response_model=ActivityPointEntryRecord,
    summary="Evaluate Activity Point Entry",
    description=(
        "Coordinator/mentor/admin reviews an activity entry and awards points. "
        "Points are capped at 20 and stored separately from academic grades."
    ),
    responses={**_401, 404: {"description": "Activity point entry not found."}},
)
def evaluate_activity_point_entry(
    entry_id: int,
    payload: EvaluateActivityPointEntryPayload,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    return ActivityPointEntryRecord(
        **activity_point_service.evaluate_activity_point_entry(db, current_user, entry_id, payload.model_dump())
    )


@router.patch(
    "/{entry_id}/attributes",
    response_model=ActivityPointEntryRecord,
    summary="Tag Activity Entry with NBA Attributes",
    description=(
        "Associate one or more NBA graduate attributes with an activity point entry for accreditation reporting."
    ),
    responses={**_401, 404: {"description": "Activity point entry or NBA attribute not found."}},
)
def tag_activity_point_entry(
    entry_id: int,
    payload: TagActivityPointEntryPayload,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    return ActivityPointEntryRecord(
        **activity_point_service.assign_nba_attributes(db, current_user, entry_id, payload.attribute_ids)
    )


@router.get(
    "/nba-attributes",
    response_model=NBAGraduateAttributeListResponse,
    summary="List NBA Graduate Attributes",
    description="Returns the seeded NBA graduate attribute reference table.",
    responses=_401,
)
def list_nba_attributes(db: Session = Depends(get_db), current_user: User = Depends(get_current_user)):
    return NBAGraduateAttributeListResponse(attributes=activity_point_service.get_nba_attributes(db))


@router.get(
    "/reports/user/{user_id}",
    response_model=ActivityPointReportResponse,
    summary="Get Activity Point NBA Coverage for User",
    description=(
        "Returns NBA attribute coverage and awarded point totals for a specific intern. "
        "Mentors may view interns in their batches; admins may view any intern."
    ),
    responses={**_401, 404: {"description": "User not found."}},
)
def get_user_report(user_id: int, db: Session = Depends(get_db), current_user: User = Depends(get_current_user)):
    return ActivityPointReportResponse(
        **activity_point_service.get_activity_coverage_for_user(db, current_user, user_id)
    )


@router.get(
    "/reports/batch/{batch_id}",
    response_model=ActivityPointReportResponse,
    summary="Get Activity Point NBA Coverage for Batch",
    description=(
        "Returns NBA attribute coverage and awarded point totals for a batch. "
        "Only mentors and admins may view batch reports."
    ),
    responses={**_401, 404: {"description": "Batch not found."}},
)
def get_batch_report(batch_id: int, db: Session = Depends(get_db), current_user: User = Depends(get_current_user)):
    return ActivityPointReportResponse(
        **activity_point_service.get_activity_coverage_for_batch(db, current_user, batch_id)
    )
