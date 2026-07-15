"""Router for the internship activity summary endpoint.

Endpoint
--------
POST /api/users/{user_id}/activity-summary

Access control (mirrors weekly-performance access rules):
  - Intern: self only
  - Mentor: interns in their accessible batches only
  - Admin: unrestricted

The endpoint requires:
  - GitLab client (optional — if absent, GitLab section shows zeros)
  - Corpus token (optional — if absent, standup section is omitted)

Both are passed as optional dependencies so the summary can be generated
even in environments where one authentication method is not available.
"""

from __future__ import annotations

from typing import Any

from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

# pyrefly: ignore [missing-import]
from app.dependencies import (
    get_current_user,
    get_db,
    get_optional_corpus_token,
)

# pyrefly: ignore [missing-import]
from app.schemas.activity_summary import ActivitySummaryRequest, ActivitySummaryResponse
from internship_activity_tracker.application import activity_summary_service
from internship_activity_tracker.infrastructure.models import User

router = APIRouter(tags=["Activity Summary"])

_401 = {401: {"description": "Login required."}}
_403 = {403: {"description": "Not authorized to view this intern's summary."}}
_404 = {404: {"description": "Intern not found."}}


def _get_optional_gitlab_client(
    request: Any = None,
) -> Any | None:
    """Return a GitLab client if one is available in the request, otherwise None.

    Unlike get_gitlab_client, this dependency never raises — it returns None
    so that summary generation can still proceed without GitLab metrics.
    """
    # We import lazily to avoid circular imports
    try:
        # pyrefly: ignore [missing-import]
        from app.dependencies import get_gitlab_client  # noqa: PLC0415

        return get_gitlab_client
    except Exception:
        return None


@router.post(
    "/{user_id}/activity-summary",
    response_model=ActivitySummaryResponse,
    summary="Generate Internship Activity Summary",
    description=(
        "Generates an objective activity summary for the specified intern, "
        "drawing on all data currently tracked by the system for the intern's full "
        "internship period (date_of_joining → today). "
        "\n\n"
        "The summary includes:\n"
        "- GitLab development activity (commits, MRs, issues, time logged)\n"
        "- Worklog entries (if feature #52 is deployed)\n"
        "- Standup participation (if a Corpus token is available)\n"
        "- Self-reported skills (if feature #50 is deployed)\n"
        "- Completed Activity Point entries (if feature #61 is deployed)\n"
        "\n\n"
        "Missing optional data sources do not cause failure — they are noted in the "
        "`partial` flag and omitted from the rendered `content`.\n\n"
        "**Access:** Intern (self), Mentor (batch access required), Admin (unrestricted)."
    ),
    response_description="Structured activity summary with full Markdown-style content.",
    # pyrefly: ignore [bad-argument-type]
    responses={**_401, **_403, **_404},
)
def generate_activity_summary(
    user_id: int,
    body: ActivitySummaryRequest = Depends(),
    db: Session = Depends(get_db),
    actor: User = Depends(get_current_user),
    corpus_token: str | None = Depends(get_optional_corpus_token),
) -> ActivitySummaryResponse:
    """Generate an internship activity summary for the given intern.

    The GitLab client is obtained from the request session when available.
    If it is not available (e.g. the actor is not GitLab-authenticated),
    the GitLab section of the summary will show zero activity but the
    summary will still be generated successfully.
    """
    # Attempt to get a GitLab client — optional, never raises
    gitlab_client: Any | None = None
    try:
        import os  # noqa: PLC0415

        from internship_activity_tracker.infrastructure.gitlab.client import GitLabClient  # noqa: PLC0415

        # Check for dev token in environment (same pattern as dependencies.py)
        dev_token = os.getenv("GITLAB_TOKEN")
        default_url = os.getenv("GITLAB_URL", "https://code.swecha.org")
        if dev_token:
            gitlab_client = GitLabClient(default_url, dev_token, is_oauth=False)
    except Exception:
        pass  # GitLab client unavailable — proceeed without it

    result = activity_summary_service.generate_summary(
        session=db,
        actor=actor,
        intern_id=user_id,
        gitlab_client=gitlab_client,
        corpus_token=corpus_token,
        start_date=body.start_date,
        end_date=body.end_date,
    )

    return ActivitySummaryResponse(
        intern_name=result.intern_name,
        intern_id=result.intern_id,
        start_date=result.start_date,
        end_date=result.end_date,
        generated_at=result.generated_at,
        document_type=result.document_type,
        content=result.content,
        partial=result.context.get("partial", False),
        context=result.context,
        sections={
            "gitlab": result.context.get("gitlab", {}),
            "worklog": result.context.get("worklog", {}),
            "standup": result.context.get("standup", {}),
            "skills": result.context.get("skills", {}),
            "activity_points": result.context.get("activity_points", {}),
        },
    )
