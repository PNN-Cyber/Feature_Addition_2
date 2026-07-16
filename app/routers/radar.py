from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy.orm import Session

# pyrefly: ignore [missing-import]
from app.dependencies import (
    get_allowed_gitlab_usernames,
    get_current_user,
    get_db,
    get_gitlab_client,
    get_optional_corpus_token,
    require_mentor_or_admin,
)

# pyrefly: ignore [missing-import]
from app.schemas.radar import BatchRadarRequest, BatchRadarResponse, RadarChartResponse
from internship_activity_tracker.application import radar_service, user_service
from internship_activity_tracker.infrastructure.corpus.client import CorpusClient
from internship_activity_tracker.infrastructure.models import User

router = APIRouter(tags=["Radar"])

_401 = {401: {"description": "Corpus or GitLab login required."}}
_403 = {403: {"description": "Mentor or admin access required."}}


def _parse_project_ids(value: str | None) -> list[int] | None:
    if not value:
        return None
    project_ids: list[int] = []
    for item in value.split(","):
        item = item.strip()
        if not item:
            continue
        try:
            project_ids.append(int(item))
        except ValueError as exc:
            raise HTTPException(
                status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
                detail="project_ids must be a comma-separated list of integers.",
            ) from exc
    return project_ids or None


def _corpus_client(token: str | None) -> CorpusClient | None:
    if not token:
        return None
    client = CorpusClient()
    client.token = token
    return client


@router.get(
    "/me",
    response_model=RadarChartResponse,
    summary="My Radar Charts",
    description=(
        "Returns normalized radar chart data for the currently logged-in intern. "
        "GitLab axes cover commits, merge requests, issues, and review comments. "
        "Corpus axes cover recordings, validated/reviewed records, contribution hours, and languages."
    ),
    response_description="GitLab and Corpus radar chart payloads for the current user.",
    # pyrefly: ignore [bad-argument-type]
    responses=_401,
)
def get_my_radar(
    since: str | None = Query(default=None, description="Start date (YYYY-MM-DD or ISO datetime)."),
    until: str | None = Query(default=None, description="End date (YYYY-MM-DD or ISO datetime)."),
    project_ids: str | None = Query(default=None, description="Comma-separated GitLab project IDs."),
    current_user: User = Depends(get_current_user),
    gitlab_client=Depends(get_gitlab_client),
    corpus_token: str | None = Depends(get_optional_corpus_token),
) -> RadarChartResponse:
    gitlab_username = (current_user.gitlab_username or "").strip()
    if not gitlab_username:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail="Your profile doesn't have a GitLab username set. Please update it via PATCH /api/me first.",
        )

    parsed_project_ids = _parse_project_ids(project_ids)
    gitlab_metrics = radar_service.calculate_gitlab_metrics(
        gitlab_client, gitlab_username, since=since, until=until, project_ids=parsed_project_ids
    )
    gitlab = radar_service.build_gitlab_radar(
        gitlab_username,
        current_user.name,
        gitlab_metrics,
        since=since,
        until=until,
    )

    corpus = None
    corpus_client = _corpus_client(corpus_token)
    corpus_username = (current_user.corpus_username or "").strip()
    if corpus_client and corpus_username:
        corpus_metrics = radar_service.calculate_corpus_metrics(
            corpus_client, corpus_username, since=since, until=until
        )
        corpus = radar_service.build_corpus_radar(
            corpus_username,
            current_user.name,
            corpus_metrics,
            since=since,
            until=until,
        )

    return RadarChartResponse(gitlab=gitlab, corpus=corpus)


@router.post(
    "/batch",
    response_model=BatchRadarResponse,
    summary="Batch Radar Charts",
    description=(
        "Returns normalized radar chart data for a selected set of interns. "
        "Each axis is normalized against the maximum raw value in the requested intern set. "
        "Mentors are limited to interns in their assigned batches; admins can request any intern."
    ),
    response_description="Radar chart payloads for each requested intern.",
    responses={**_401, **_403},
)
def get_batch_radar(
    body: BatchRadarRequest,
    db: Session = Depends(get_db),
    gitlab_client=Depends(get_gitlab_client),
    current_user: User = Depends(require_mentor_or_admin),
    allowed_usernames: list[str] | None = Depends(get_allowed_gitlab_usernames),
    corpus_token: str | None = Depends(get_optional_corpus_token),
) -> BatchRadarResponse:
    requested_usernames = [username.strip() for username in body.usernames if username.strip()]
    if not requested_usernames:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail="At least one GitLab username is required.",
        )

    allowed = set(allowed_usernames) if allowed_usernames is not None else None
    usernames = [username for username in requested_usernames if allowed is None or username in allowed]
    parsed_project_ids = _parse_project_ids(body.project_ids)
    user_map = user_service.get_users_by_usernames(db, usernames)

    gitlab_metrics_by_user = {
        username: radar_service.calculate_gitlab_metrics(
            gitlab_client, username, since=body.since, until=body.until, project_ids=parsed_project_ids
        )
        for username in usernames
    }
    gitlab_max_values = radar_service.max_values_for(gitlab_metrics_by_user, radar_service.GITLAB_AXES)

    corpus_client = _corpus_client(corpus_token)
    corpus_usernames_by_gitlab: dict[str, str] = {}
    for index, username in enumerate(requested_usernames):
        mapped = (
            body.corpus_usernames[index].strip() if body.corpus_usernames and index < len(body.corpus_usernames) else ""
        )
        db_user = user_map.get(username) if username in usernames else None
        corpus_username = mapped or (db_user or {}).get("corpus_username") or ""
        if username in usernames and corpus_username:
            corpus_usernames_by_gitlab[username] = corpus_username

    corpus_metrics_by_user = {}
    if corpus_client:
        corpus_metrics_by_user = {
            username: radar_service.calculate_corpus_metrics(
                corpus_client, corpus_username, since=body.since, until=body.until
            )
            for username, corpus_username in corpus_usernames_by_gitlab.items()
        }
    corpus_max_values = radar_service.max_values_for(corpus_metrics_by_user, radar_service.CORPUS_AXES)

    responses = []
    for username in usernames:
        db_user = user_map.get(username) or {}
        display_name = db_user.get("name") or username
        gitlab = radar_service.build_gitlab_radar(
            username,
            display_name,
            gitlab_metrics_by_user.get(username, {}),
            since=body.since,
            until=body.until,
            max_values=gitlab_max_values,
        )
        corpus = None
        corpus_username = corpus_usernames_by_gitlab.get(username)
        if corpus_username and corpus_client:
            corpus = radar_service.build_corpus_radar(
                corpus_username,
                display_name,
                corpus_metrics_by_user.get(username, {}),
                since=body.since,
                until=body.until,
                max_values=corpus_max_values,
            )
        responses.append(RadarChartResponse(gitlab=gitlab, corpus=corpus))

    return BatchRadarResponse(interns=responses)
