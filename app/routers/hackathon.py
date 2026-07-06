from fastapi import APIRouter, Depends, Query, Response
from sqlalchemy.orm import Session

from app.dependencies import get_db, require_mentor_or_admin  # pyrefly: ignore [missing-import]

# pyrefly: ignore [missing-import]
from app.schemas.hackathon import HackathonDetailResponse
from internship_activity_tracker.application import hackathon_service
from internship_activity_tracker.infrastructure.models import User

router = APIRouter(tags=["Hackathon"])

_401 = {401: {"description": "Corpus login required."}}
_403 = {403: {"description": "Mentor or admin access required."}}


@router.get(
    "/{hackathon_id}",
    response_model=HackathonDetailResponse,
    summary="Hackathon Detail",
    description="Returns a hackathon detail page with ranked submissions and evaluation scores.",
    response_description="Hackathon detail with ranked submissions.",
    responses={**_401, **_403},
)
def get_hackathon_detail(
    hackathon_id: int,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_mentor_or_admin),
    sort_by: str = Query(default="score", description="Sort by score, date, or team_name."),
    descending: bool = Query(default=True, description="Sort descending when true."),
) -> HackathonDetailResponse:
    detail = hackathon_service.get_hackathon_detail(db, hackathon_id, sort_by=sort_by, descending=descending)
    return HackathonDetailResponse(**detail)


@router.get(
    "/{hackathon_id}/export",
    summary="Export Hackathon Submissions",
    description="Exports hackathon submissions as CSV for offline review.",
    responses={**_401, **_403},
)
def export_hackathon_submissions(
    hackathon_id: int,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_mentor_or_admin),
    sort_by: str = Query(default="score", description="Sort by score, date, or team_name."),
    descending: bool = Query(default=True, description="Sort descending when true."),
) -> Response:
    content = hackathon_service.export_hackathon_submissions_csv(
        db, hackathon_id, sort_by=sort_by, descending=descending
    )
    return Response(
        content=content,
        media_type="text/csv",
        headers={"Content-Disposition": f"attachment; filename=hackathon-{hackathon_id}.csv"},
    )
