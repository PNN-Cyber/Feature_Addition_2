from __future__ import annotations

import os
from typing import Generator

from fastapi import Depends, Header, HTTPException, Request, status
from sqlalchemy.orm import Session

# pyrefly: ignore [missing-import]
from app.session_store import SessionData, get_session
from internship_activity_tracker.application.auth_service import (
    DEFAULT_GITLAB_URL,
    sync_user_from_corpus,
    validate_gitlab_access_token,
)
from internship_activity_tracker.application.exceptions import AppError
from internship_activity_tracker.application.user_service import get_user_by_corpus_username
from internship_activity_tracker.domain.auth.corpus_service import fetch_profile
from internship_activity_tracker.infrastructure.database import get_session as get_db_session
from internship_activity_tracker.infrastructure.gitlab.client import GitLabClient
from internship_activity_tracker.infrastructure.models import User

_IS_DEV = os.getenv("DEBUG", "false").lower() in ("true", "1")
_ADMIN_CORPUS_USERNAMES: set[str] = {
    u.strip().lower() for u in os.getenv("ADMIN_CORPUS_USERNAMES", "").split(",") if u.strip()
}
_FACULTY_CORPUS_USERNAMES: set[str] = {
    u.strip().lower() for u in os.getenv("FACULTY_CORPUS_USERNAMES", "").split(",") if u.strip()
}
_INCHARGE_CORPUS_USERNAMES: set[str] = {
    u.strip().lower() for u in os.getenv("INCHARGE_CORPUS_USERNAMES", "").split(",") if u.strip()
}


def get_db() -> Generator[Session, None, None]:
    with get_db_session() as session:
        yield session


def _get_user_from_session(db: Session, browser_session: SessionData | None) -> User | None:
    if browser_session is None or not browser_session.corpus_username:
        return None
    return get_user_by_corpus_username(db, browser_session.corpus_username)


def _elevate_admin(user: User) -> User:
    uname = user.corpus_username.lower() if user.corpus_username else ""
    if uname in _ADMIN_CORPUS_USERNAMES:
        user.role = "admin"
    elif uname in _FACULTY_CORPUS_USERNAMES:
        user.role = "faculty"
    elif uname in _INCHARGE_CORPUS_USERNAMES:
        user.role = "incharge"
    return user

def resolve_user_from_request(
    request: Request,
    db: Session,
    authorization: str | None = None,
    x_corpus_token: str | None = None,
) -> tuple[User, SessionData | None]:
    """Resolve the authenticated user from the session cookie, falling back to
    the ``Authorization: Bearer`` token (or ``X-Corpus-Token`` in dev) when the
    cookie/session is missing or has no user.

    Raises ``HTTPException(401)`` when no user can be resolved. On success the
    resolved token is stamped onto an existing in-memory session so subsequent
    cookie-based calls keep working (self-heal for cross-origin / multi-worker
    cases where the cookie never reached the server this request).

    Returns ``(user, browser_session)`` — ``browser_session`` is ``None`` when
    no ``iat_session`` cookie was present (e.g. cross-site cookie blocked).
    """
    browser_session = get_session(request)
    user = _get_user_from_session(db, browser_session)
    if user is not None:
        return _elevate_admin(user), browser_session

    token = ""
    if _IS_DEV and x_corpus_token:
        token = x_corpus_token
    elif authorization and authorization.lower().startswith("bearer "):
        token = authorization.split(" ", 1)[1].strip()
    elif browser_session and browser_session.corpus_token:
        token = browser_session.corpus_token

    if not token:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Corpus login required.")

    try:
        profile = fetch_profile(token)
        user = sync_user_from_corpus(db, profile)
        if browser_session is not None:
            browser_session.corpus_token = token
            browser_session.corpus_username = user.corpus_username
        return _elevate_admin(user), browser_session
    except AppError as exc:
        raise HTTPException(status_code=exc.status_code, detail=exc.message) from exc
    except Exception as exc:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail=str(exc)) from exc


def get_current_user(
    request: Request,
    db: Session = Depends(get_db),
    authorization: str | None = Header(default=None, include_in_schema=False),
    x_corpus_token: str | None = Header(default=None, include_in_schema=False),
) -> User:
    user, _browser_session = resolve_user_from_request(
        request, db, authorization=authorization, x_corpus_token=x_corpus_token
    )
    return user


def get_corpus_token(
    request: Request, authorization: str | None = Header(default=None, include_in_schema=False)
) -> str:
    browser_session = get_session(request)
    if browser_session and browser_session.corpus_token:
        return browser_session.corpus_token
    if authorization and authorization.lower().startswith("bearer "):
        return authorization.split(" ", 1)[1].strip()
    raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Corpus token not found.")


def get_optional_corpus_token(
    request: Request, authorization: str | None = Header(default=None, include_in_schema=False)
) -> str | None:
    """Like get_corpus_token but returns None instead of raising 401 when no token is present."""
    browser_session = get_session(request)
    if browser_session and browser_session.corpus_token:
        return browser_session.corpus_token
    if authorization and authorization.lower().startswith("bearer "):
        return authorization.split(" ", 1)[1].strip()
    return None


def get_gitlab_client(
    request: Request,
    x_gitlab_token: str | None = Header(default=None, include_in_schema=False),
) -> Generator[GitLabClient, None, None]:
    browser_session = get_session(request)
    client: GitLabClient | None = None
    try:
        if _IS_DEV and x_gitlab_token:
            client = GitLabClient(DEFAULT_GITLAB_URL, x_gitlab_token, is_oauth=False)
        elif browser_session and browser_session.gitlab_token:
            client = GitLabClient(
                browser_session.gitlab_url or DEFAULT_GITLAB_URL,
                browser_session.gitlab_token,
                is_oauth=browser_session.gitlab_auth_type == "oauth",
            )
        else:
            fallback_token = os.getenv("GITLAB_TOKEN", "").strip()
            if fallback_token:
                client = GitLabClient(DEFAULT_GITLAB_URL, fallback_token)
    except RuntimeError as exc:
        raise HTTPException(status_code=status.HTTP_503_SERVICE_UNAVAILABLE, detail=str(exc)) from exc

    if client is None:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="GitLab login required.")

    try:
        yield client
    finally:
        client.close()


def get_gitlab_identity(request: Request) -> dict:
    browser_session = get_session(request)
    if not browser_session or not browser_session.gitlab_token:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="GitLab login required.")
    try:
        return validate_gitlab_access_token(
            browser_session.gitlab_url or DEFAULT_GITLAB_URL,
            browser_session.gitlab_token,
            is_oauth=browser_session.gitlab_auth_type == "oauth",
            prefer_rest=True,
        )
    except AppError as exc:
        raise HTTPException(status_code=exc.status_code, detail=exc.message) from exc


def require_mentor_or_admin(user: User = Depends(get_current_user)) -> User:
    if user.role not in {"mentor", "admin"}:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Mentor or admin access required.")
    return user


def require_faculty_or_admin(user: User = Depends(get_current_user)) -> User:
    if user.role not in {"faculty", "admin"}:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Faculty or admin access required.")
    return user


def require_incharge_or_admin(user: User = Depends(get_current_user)) -> User:
    if user.role not in {"incharge", "admin"}:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Incharge or admin access required.")
    return user


def require_review_access(user: User = Depends(get_current_user)) -> User:
    """Mentor, faculty, incharge, or admin — read-style oversight access."""
    if user.role not in {"mentor", "faculty", "incharge", "admin"}:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Elevated access required.")
    return user


def require_mentor_or_admin(user: User = Depends(get_current_user)) -> User:
    if user.role not in {"mentor", "admin"}:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Mentor or admin access required.")
    return user


def get_mentor_allowed_batch_ids(user: User = Depends(get_current_user)) -> list[int] | None:
    if user.role in {"admin", "faculty", "incharge"}:
        return None
    if user.role == "mentor":
        return [assignment.batch_id for assignment in user.mentor_batches]
    return [user.batch_id] if user.batch_id else []


def get_allowed_gitlab_usernames(
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
) -> list[str] | None:
   if user.role in {"admin", "faculty", "incharge"}:
        return None
    from sqlalchemy import select

    from internship_activity_tracker.infrastructure.models import User as DbUser

    if user.role == "mentor":
        batch_ids = [assignment.batch_id for assignment in user.mentor_batches]
        rows = db.scalars(select(DbUser).where(DbUser.batch_id.in_(batch_ids))).all() if batch_ids else []
        return [row.gitlab_username for row in rows if row.gitlab_username]
    if user.gitlab_username:
        return [user.gitlab_username]
    return []
