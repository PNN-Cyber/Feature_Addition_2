
from fastapi import APIRouter, Depends, HTTPException, status
from fastapi.responses import Response
from sqlalchemy.orm import Session

from app.dependencies import get_current_user, get_db, get_gitlab_client
from internship_activity_tracker.application.exceptions import ForbiddenError, NotFoundError
from internship_activity_tracker.application.id_card_service import generate_id_card_pdf
from internship_activity_tracker.infrastructure.gitlab.client import GitLabClient
from internship_activity_tracker.infrastructure.models import User

router = APIRouter(tags=["Documents"])

_401 = {401: {"description": "Corpus login required."}}
_403 = {403: {"description": "Forbidden."}}
_404 = {404: {"description": "User not found."}}


@router.post(
    "/id-card/generate",
    summary="Generate ID Card",
    description="Generates an ID card PDF for a user.",
    responses={**_401, **_403, **_404, 200: {"content": {"application/pdf": {}}}},
)
def generate_id_card(
    target_user_id: int,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
    gitlab_client: GitLabClient = Depends(get_gitlab_client),
):
    try:
        pdf_bytes = generate_id_card_pdf(db, current_user, target_user_id, gitlab_client=gitlab_client)

        return Response(
            content=pdf_bytes,
            media_type="application/pdf",
            headers={"Content-Disposition": f'attachment; filename="id_card_{target_user_id}.pdf"'}
        )
    except ForbiddenError as e:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail=str(e))
    except NotFoundError as e:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(e))
    except Exception as e:
        raise HTTPException(status_code=status.HTTP_500_INTERNAL_SERVER_ERROR, detail=str(e))
