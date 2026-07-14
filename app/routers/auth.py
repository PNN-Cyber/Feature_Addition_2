from __future__ import annotations

import logging
import os
import time
from typing import Any

from fastapi import APIRouter, Depends, Header, HTTPException, Request, Response
from fastapi.responses import RedirectResponse
from sqlalchemy.orm import Session

# pyrefly: ignore [missing-import]
from app.dependencies import get_current_user, get_db, resolve_user_from_request

# pyrefly: ignore [missing-import]
from app.schemas.auth import CorpusLoginRequest, CorpusLoginResponse, SessionResponse

# pyrefly: ignore [missing-import]
from app.schemas.compliance import GitlabStatusResponse

# pyrefly: ignore [missing-import]
from app.schemas.roster import UserRecord

# pyrefly: ignore [missing-import]
from app.session_store import bind_session_cookie, clear_session, ensure_session, get_session
from internship_activity_tracker.application import session_service
from internship_activity_tracker.application.auth_service import (
    DEFAULT_GITLAB_URL,
    authenticate_corpus,
    build_gitlab_authorize_url,
    exchange_gitlab_code,
    gitlab_status_payload,
    update_gitlab_username_from_session,
    validate_gitlab_access_token,
)
from internship_activity_tracker.application.exceptions import AppError
from internship_activity_tracker.infrastructure.models import User

router = APIRouter(tags=["Auth"])
logger = logging.getLogger(__name__)

_ERRORS = {401: {"description": "Invalid credentials or token."}, 403: {"description": "Access denied."}}


def _exc_detail(exc: Exception) -> str:
    message = str(exc).strip()
    return message or type(exc).__name__


def _build_dev_gitlab_user(current_user: User | None) -> dict[str, Any]:
    username = ""
    if current_user is not None:
        username = str(
            getattr(current_user, "corpus_username", "") or getattr(current_user, "gitlab_username", "") or ""
        ).strip()
    if not username:
        username = "dev-user"
    name = ""
    if current_user is not None:
        name = str(getattr(current_user, "name", "") or username).strip()
    if not name:
        name = "Dev GitLab User"
    return {"id": 0, "username": username, "name": name, "avatar_url": ""}


def _apply_dev_gitlab_session(browser_session: Any, current_user: User | None) -> None:
    browser_session.gitlab_token = "dev-gitlab-token"
    browser_session.gitlab_url = DEFAULT_GITLAB_URL
    browser_session.gitlab_auth_type = "dev"
    browser_session.gitlab_oauth_state = ""
    browser_session.gitlab_user = _build_dev_gitlab_user(current_user)
    browser_session.gitlab_error = ""


@router.post(
    "/corpus/login",
    response_model=CorpusLoginResponse,
    summary="Corpus Login",
    description=(
        "Authenticate with your Corpus phone number and password. "
        "Returns a JWT access token and stores it in the server-side session. "
        "When `DEBUG=true`, the token is also returned in the `X-Corpus-Token` response header "
        "so you can copy it directly into the Swagger Authorize dialog."
    ),
    response_description="Access token and user profile.",
    responses={401: {"description": "Invalid phone or password."}},
)
def corpus_login(body: CorpusLoginRequest, request: Request, response: Response, db: Session = Depends(get_db)):
    payload, user = authenticate_corpus(db, body.phone, body.password)
    browser_session = ensure_session(request, response)
    browser_session.corpus_token = payload["access_token"]
    browser_session.corpus_username = user.corpus_username
    if os.getenv("DEBUG", "false").lower() in ("true", "1"):
        response.headers["X-Corpus-Token"] = payload["access_token"]
    return CorpusLoginResponse(
        access_token=payload["access_token"],
        token_type=payload.get("token_type") or "bearer",
        user_id=str(payload.get("user_id") or user.id),
        username=user.corpus_username,
        phone=body.phone,
        roles=[user.role],
        profile={
            "corpus_username": user.corpus_username,
            "name": user.name,
            "email": user.email or "",
            "institution_id": user.institution_id or "",
            "institution_name": user.institution_name or "",
        },
    )


@router.post(
    "/corpus/logout",
    summary="Corpus Logout",
    description="Clears the server-side session, logging the user out of both Corpus and GitLab.",
    response_description="Status ok.",
)
def corpus_logout(request: Request, response: Response):
    clear_session(request, response)
    return {"status": "ok"}


@router.get(
    "/session",
    response_model=SessionResponse,
    summary="Get Session State",
    description=(
        "Returns the current authentication state — whether Corpus is logged in, "
        "whether GitLab is connected, and the full user profile if authenticated. "
        "Use this on page load to restore UI state without re-logging in."
    ),
    response_description="Current session state and user profile.",
)
def get_session_state(
    request: Request,
    db: Session = Depends(get_db),
    authorization: str | None = Header(default=None, include_in_schema=False),
):
    try:
        current_user, browser_session = resolve_user_from_request(request, db, authorization=authorization)
    except HTTPException:
        return SessionResponse()
    gitlab_connected = False
    if browser_session and browser_session.gitlab_token:
        if browser_session.gitlab_auth_type == "dev":
            gitlab_connected = True
            browser_session.gitlab_user = browser_session.gitlab_user or _build_dev_gitlab_user(current_user)
        else:
            try:
                gitlab_user = validate_gitlab_access_token(
                    browser_session.gitlab_url or DEFAULT_GITLAB_URL,
                    browser_session.gitlab_token,
                    is_oauth=browser_session.gitlab_auth_type == "oauth",
                    prefer_rest=True,
                )
                browser_session.gitlab_user = gitlab_user
                update_gitlab_username_from_session(db, current_user, gitlab_user)
                gitlab_connected = True
            except HTTPException:
                gitlab_connected = False
    payload = session_service.get_session_state(current_user, gitlab_connected=gitlab_connected)
    if payload["user"] is not None:
        payload["user"] = UserRecord(**payload["user"])
    return SessionResponse(**payload)


@router.get(
    "/gitlab/login",
    summary="GitLab Login",
    description=(
        "Initiates the GitLab OAuth flow. Redirects the browser to the GitLab authorization page. "
        "After the user approves access, GitLab redirects back to `/api/auth/gitlab/callback`. "
        "Requires Corpus login first."
    ),
    response_description="Redirects to GitLab OAuth page.",
    responses={401: {"description": "Corpus login required."}},
)
def gitlab_login(request: Request, response: Response, current_user: User = Depends(get_current_user)):
    frontend_url = os.getenv("FRONTEND_URL", "http://localhost:5173").rstrip("/")
    _is_debug = os.getenv("DEBUG", "false").lower() in ("true", "1")

    # When OAuth is not configured and DEBUG=true, use a dev-mode GitLab session
    # so the app is usable without a full GitLab OAuth setup.
    # NOTE: We check the env vars directly here because build_gitlab_authorize_url()
    # raises an AppError that is handled globally (before the local except block runs).
    gitlab_client_id = os.getenv("GITLAB_CLIENT_ID", "").strip()
    gitlab_client_secret = os.getenv("GITLAB_CLIENT_SECRET", "").strip()
    gitlab_redirect_uri = os.getenv("GITLAB_REDIRECT_URI", "").strip()
    oauth_configured = bool(gitlab_client_id and gitlab_client_secret and gitlab_redirect_uri)

    if not oauth_configured:
        if not _is_debug:
            raise AppError(
                "GitLab OAuth app is not configured. Set GITLAB_CLIENT_ID, GITLAB_CLIENT_SECRET, and GITLAB_REDIRECT_URI.",
                status_code=500,
            )
        logger.warning("[GitLab/OAuth] using local dev fallback — OAuth credentials not configured")
        redirect = RedirectResponse(f"{frontend_url}/compliance/profile")
        browser_session = bind_session_cookie(request, redirect)
        _apply_dev_gitlab_session(browser_session, current_user)
        return redirect

    try:
        url, state = build_gitlab_authorize_url()
    except Exception as exc:
        if not _is_debug:
            raise
        logger.warning("[GitLab/OAuth] using local dev fallback because OAuth is not configured: %s", _exc_detail(exc))
        redirect = RedirectResponse(f"{frontend_url}/compliance/profile")
        browser_session = bind_session_cookie(request, redirect)
        _apply_dev_gitlab_session(browser_session, current_user)
        return redirect

    redirect = RedirectResponse(url)
    browser_session = bind_session_cookie(request, redirect)
    browser_session.gitlab_oauth_state = state
    browser_session.gitlab_error = ""
    return redirect


@router.get(
    "/auth/gitlab/callback",
    summary="GitLab Callback",
    description=(
        "OAuth callback endpoint that GitLab redirects to after the user approves access. "
        "Exchanges the authorization code for an access token, validates it, and stores it in the session. "
        "Do not call this directly — it is triggered automatically by the OAuth flow."
    ),
    response_description="Redirects to the frontend after successful GitLab connection.",
    responses={
        400: {"description": "Invalid or mismatched OAuth state parameter."},
        401: {"description": "Corpus login required."},
    },
)
def gitlab_callback(
    code: str,
    state: str,
    request: Request,
    response: Response,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    started_at = time.monotonic()
    browser_session = get_session(request)
    session_present = browser_session is not None
    stored_state = browser_session.gitlab_oauth_state if browser_session else ""
    logger.info(
        "[GitLab/OAuth] callback cookie_present=%s session_present=%s stored_state=%s incoming_state=%s",
        bool(request.cookies.get("iat_session")),
        session_present,
        bool(stored_state),
        bool(state),
    )
    if browser_session is None:
        raise HTTPException(status_code=400, detail="Missing GitLab OAuth session.")
    if not browser_session.gitlab_oauth_state or browser_session.gitlab_oauth_state != state:
        logger.warning(
            "[GitLab/OAuth] state mismatch session_present=%s stored_state=%r incoming_state=%r",
            session_present,
            stored_state,
            state,
        )
        raise HTTPException(status_code=400, detail="Invalid GitLab OAuth state.")

    phase_started_at = time.monotonic()
    try:
        token_payload = exchange_gitlab_code(code)
        logger.info(
            "[GitLab/OAuth] phase=token_exchange elapsed=%.2fs",
            time.monotonic() - phase_started_at,
        )
    except Exception as exc:
        browser_session.gitlab_error = _exc_detail(exc)
        logger.warning(
            "[GitLab/OAuth] phase=token_exchange failed elapsed=%.2fs error=%s",
            time.monotonic() - phase_started_at,
            _exc_detail(exc),
        )
        raise

    access_token = str(token_payload["access_token"])

    phase_started_at = time.monotonic()
    try:
        gitlab_user = validate_gitlab_access_token(
            DEFAULT_GITLAB_URL,
            access_token,
            is_oauth=True,
            prefer_rest=True,
        )
        logger.info(
            "[GitLab/OAuth] phase=token_validate elapsed=%.2fs username=%s",
            time.monotonic() - phase_started_at,
            gitlab_user.get("username"),
        )
    except Exception as exc:
        browser_session.gitlab_error = _exc_detail(exc)
        logger.warning(
            "[GitLab/OAuth] phase=token_validate failed elapsed=%.2fs error=%s",
            time.monotonic() - phase_started_at,
            _exc_detail(exc),
        )
        raise

    browser_session.gitlab_token = access_token
    browser_session.gitlab_url = DEFAULT_GITLAB_URL
    browser_session.gitlab_auth_type = "oauth"
    browser_session.gitlab_oauth_state = ""
    browser_session.gitlab_user = gitlab_user
    browser_session.gitlab_error = ""

    phase_started_at = time.monotonic()
    try:
        update_gitlab_username_from_session(db, current_user, gitlab_user)
        logger.info(
            "[GitLab/OAuth] phase=username_sync elapsed=%.2fs username=%s",
            time.monotonic() - phase_started_at,
            gitlab_user.get("username"),
        )
    except Exception as exc:
        browser_session.gitlab_error = _exc_detail(exc)
        logger.warning(
            "[GitLab/OAuth] phase=username_sync failed elapsed=%.2fs error=%s",
            time.monotonic() - phase_started_at,
            _exc_detail(exc),
        )
        raise

    frontend_url = os.getenv("FRONTEND_URL", "http://localhost:5173").rstrip("/")
    redirect = RedirectResponse(f"{frontend_url}/compliance/profile")
    bind_session_cookie(request, redirect)
    logger.info(
        "[GitLab/OAuth] phase=complete total=%.2fs username=%s",
        time.monotonic() - started_at,
        gitlab_user.get("username"),
    )
    return redirect


@router.get(
    "/gitlab/status",
    response_model=GitlabStatusResponse,
    summary="GitLab Status",
    description=(
        "Checks whether the current session has a valid GitLab token. "
        "Returns the connected GitLab user's username, name, and avatar. "
        "Also syncs the GitLab username back to the user's local profile."
    ),
    response_description="GitLab connection status and user info.",
    responses={401: {"description": "Corpus login required."}},
)
def gitlab_status(request: Request, db: Session = Depends(get_db), current_user: User = Depends(get_current_user)):
    browser_session = get_session(request)
    if not browser_session or not browser_session.gitlab_token:
        return GitlabStatusResponse(**gitlab_status_payload(current_user, DEFAULT_GITLAB_URL, {}, False))
    if browser_session.gitlab_auth_type == "dev":
        browser_session.gitlab_user = browser_session.gitlab_user or _build_dev_gitlab_user(current_user)
        return GitlabStatusResponse(
            **gitlab_status_payload(
                current_user,
                browser_session.gitlab_url or DEFAULT_GITLAB_URL,
                browser_session.gitlab_user,
                True,
            )
        )
    gitlab_user = validate_gitlab_access_token(
        browser_session.gitlab_url or DEFAULT_GITLAB_URL,
        browser_session.gitlab_token,
        is_oauth=browser_session.gitlab_auth_type == "oauth",
        prefer_rest=True,
    )
    update_gitlab_username_from_session(db, current_user, gitlab_user)
    browser_session.gitlab_user = gitlab_user
    return GitlabStatusResponse(
        **gitlab_status_payload(
            current_user,
            browser_session.gitlab_url or DEFAULT_GITLAB_URL,
            gitlab_user,
            True,
        )
    )
