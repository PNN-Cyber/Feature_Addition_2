from __future__ import annotations

import os

import requests
from fastapi import APIRouter, Depends, HTTPException, Request, Response, status

# pyrefly: ignore [missing-import]
from app.dependencies import get_current_user, get_moodle_token

# pyrefly: ignore [missing-import]
from app.schemas.moodle import MoodleLoginPayload, MoodleLoginResponse, TrainingProgressResponse

# pyrefly: ignore [missing-import]
from app.session_store import ensure_session
from internship_activity_tracker.application import moodle_service
from internship_activity_tracker.application.exceptions import NotFoundError
from internship_activity_tracker.infrastructure.models import User
from internship_activity_tracker.infrastructure.moodle.client import MoodleClient

router = APIRouter(tags=["Moodle"])

_401 = {401: {"description": "Corpus login required."}}


def _moodle_client(token: str) -> MoodleClient:
    client = MoodleClient()
    client.token = token
    return client


@router.post(
    "/login",
    response_model=MoodleLoginResponse,
    summary="Moodle Login",
    description=(
        "Authenticate with your learning.swecha.org (Moodle) username and password. "
        "Returns a web-service token and stores it in the server-side session. Requires Corpus login first."
    ),
    responses={**_401, 401: {"description": "Invalid Moodle username or password."}},
)
def moodle_login(
    body: MoodleLoginPayload,
    request: Request,
    response: Response,
    current_user: User = Depends(get_current_user),
):
    client = MoodleClient()
    try:
        token = client.login(body.username, body.password)
    except requests.HTTPError as exc:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Invalid Moodle credentials.") from exc
    except Exception as exc:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail=str(exc)) from exc

    browser_session = ensure_session(request, response)
    browser_session.moodle_token = token
    if os.getenv("DEBUG", "false").lower() in ("true", "1"):
        response.headers["X-Moodle-Token"] = token
    return MoodleLoginResponse(token=token)


@router.get(
    "/training-progress",
    response_model=TrainingProgressResponse,
    summary="Get My Training Progress",
    description=(
        "Returns the authenticated intern's completion %, per-activity completion, and grades "
        "for each configured training course (MOODLE_TRAINING_COURSE_IDS). "
        "Resolves the Moodle account via the user's email, falling back to global_email."
    ),
    responses={
        **_401,
        401: {"description": "Moodle login required."},
        404: {"description": "No Moodle account found for this user's email(s)."},
        422: {"description": "User has no email on file to resolve a Moodle account."},
    },
)
def get_training_progress(
    moodle_token: str = Depends(get_moodle_token),
    current_user: User = Depends(get_current_user),
):
    emails = [e for e in (current_user.email, current_user.global_email) if e]
    if not emails:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY, detail="No email on file to resolve a Moodle account."
        )

    client = _moodle_client(moodle_token)
    not_found: NotFoundError = NotFoundError("No Moodle account found for this user's email(s).")
    for email in emails:
        try:
            return TrainingProgressResponse(**moodle_service.get_training_progress(client, email))
        except NotFoundError as exc:
            not_found = exc
            continue
        except requests.HTTPError as exc:
            raise HTTPException(status_code=status.HTTP_502_BAD_GATEWAY, detail="Moodle request failed.") from exc

    raise not_found  # handled globally by app_error_handler -> 404
