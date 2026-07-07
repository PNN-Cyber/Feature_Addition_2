from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.orm import Session

from app.dependencies import get_corpus_token, get_current_user, get_db
from internship_activity_tracker.application.exceptions import AppError
from internship_activity_tracker.application.internship_summary_service import generate_internship_summary
from internship_activity_tracker.infrastructure.models import User

router = APIRouter(tags=["Internships"])


def get_gitlab_client():
    from internship_activity_tracker.infrastructure.gitlab.client import GitLabClient

    # Instantiate with a dummy token or from settings if applicable
    # The actual get_single_weekly_activity does try to use it.
    # In a real environment, this might be a Depends.
    return GitLabClient("dummy_url", "dummy_token")


@router.post(
    "/{internship_id}/generate-summary",
    summary="Generate Internship Activity Summary",
    description="Generates an activity summary PDF for the given intern and uploads it to Corpus.",
)
def generate_summary(
    internship_id: int,
    db: Session = Depends(get_db),
    corpus_token: str = Depends(get_corpus_token),
    current_user: User = Depends(get_current_user),
):
    # Basic permission check
    if current_user.role not in ("admin", "incharge") and current_user.id != internship_id:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="You do not have permission to generate this summary.",
        )

    try:
        gl_client = get_gitlab_client()
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Failed to initialize GitLab client: {e}")

    try:
        result = generate_internship_summary(db, corpus_token, internship_id, gl_client)
        db.commit()
        return result
    except AppError as exc:
        db.rollback()
        raise HTTPException(status_code=exc.status_code, detail=exc.message)
    except Exception as e:
        db.rollback()
        raise HTTPException(status_code=400, detail=str(e))
