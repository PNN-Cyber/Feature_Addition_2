from fastapi import APIRouter, Depends, HTTPException, Query, status

# pyrefly: ignore [missing-import]
from app.dependencies import get_current_user, get_gitlab_client

# pyrefly: ignore [missing-import]
from app.schemas.readme import ReadmeContentResponse, ReadmeListResponse
from internship_activity_tracker.application import readme_service
from internship_activity_tracker.infrastructure.models import User

router = APIRouter(tags=["Readme"])

_401 = {401: {"description": "Corpus or GitLab login required."}}


@router.get(
    "/{project_id}",
    response_model=ReadmeListResponse,
    summary="List README Files",
    description=(
        "Discovers all README files in the given GitLab project on the specified branch. "
        "Files whose basename starts with 'README' (case-insensitive) are included — "
        "for example README.md, README.rst, docs/README.md. "
        "The root-level README.md is flagged as the default."
    ),
    response_description="List of README files with a default indicator.",
    # pyrefly: ignore [bad-argument-type]
    responses={**_401, 502: {"description": "GitLab API unreachable."}},
)
def list_readmes(
    project_id: int,
    branch: str | None = Query(
        default=None,
        description="Git branch to scan. Defaults to the project's default branch.",
    ),
    client=Depends(get_gitlab_client),
    current_user: User = Depends(get_current_user),
):
    _ = current_user  # auth gate only
    try:
        payload = readme_service.list_project_readmes(client, project_id, branch=branch)
    except Exception as exc:
        raise HTTPException(
            status_code=status.HTTP_502_BAD_GATEWAY,
            detail=f"Failed to list README files from GitLab: {exc}",
        ) from exc
    return ReadmeListResponse(**payload)


@router.get(
    "/{project_id}/content",
    response_model=ReadmeContentResponse,
    summary="Get README Content",
    description=(
        "Fetches and returns the decoded text content of a specific README file "
        "from a GitLab project. The file path must be provided as a query parameter."
    ),
    response_description="Decoded README content.",
    # pyrefly: ignore [bad-argument-type]
    responses={
        **_401,
        404: {"description": "README file not found in the project."},
        502: {"description": "GitLab API unreachable."},
    },
)
def get_readme_content(
    project_id: int,
    file_path: str = Query(
        ...,
        description="Path of the README file within the repository, e.g. 'README.md' or 'docs/README.md'.",
    ),
    branch: str | None = Query(
        default=None,
        description="Git branch to read from. Defaults to the project's default branch.",
    ),
    client=Depends(get_gitlab_client),
    current_user: User = Depends(get_current_user),
):
    _ = current_user  # auth gate only
    try:
        payload = readme_service.get_project_readme_content(client, project_id, file_path, branch=branch)
    except FileNotFoundError as exc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(exc)) from exc
    except Exception as exc:
        raise HTTPException(
            status_code=status.HTTP_502_BAD_GATEWAY,
            detail=f"Failed to fetch README content from GitLab: {exc}",
        ) from exc
    return ReadmeContentResponse(**payload)
