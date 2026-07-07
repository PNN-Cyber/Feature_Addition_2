from __future__ import annotations

import os
import secrets
from typing import Any
from urllib.parse import urlencode

import requests
from sqlalchemy import select
from sqlalchemy.orm import Session

from internship_activity_tracker.application.exceptions import AppError, ConflictError, UnauthorizedError
from internship_activity_tracker.application.institution_service import sync_institution
from internship_activity_tracker.application.serializers import user_to_dict
from internship_activity_tracker.domain.auth import corpus_service
from internship_activity_tracker.infrastructure.gitlab.network import get_user_from_token
from internship_activity_tracker.infrastructure.models import User

DEFAULT_GITLAB_URL = os.getenv("GITLAB_URL", "https://code.swecha.org").rstrip("/")


def _corpus_is_admin(me: dict[str, Any]) -> bool:
    roles = me.get("roles") or []
    if isinstance(roles, str):
        roles = [roles]
    for role in roles:
        if isinstance(role, dict):
            candidate = str(role.get("name") or role.get("role") or "").lower()
        else:
            candidate = str(role).lower()
        if candidate == "admin":
            return True
    return False


def sync_user_from_corpus(session: Session, me: dict[str, Any], *, corpus_token: str | None = None) -> User:
    username = str(me.get("username") or "").strip()
    if not username:
        raise UnauthorizedError("Corpus profile did not include a username.")

    user = session.scalar(select(User).where(User.corpus_username == username))
    should_promote_admin = _corpus_is_admin(me)
    full_name = str(me.get("full_name") or me.get("name") or username).strip()
    email = str(me.get("email") or "").strip() or None
    institution_name = str(me.get("institution_name") or "").strip() or None

    # institution_id is a FK to institutions.id — it can only be set once that
    # institution has been synced locally (cache hit or freshly fetched from
    # Corpus). If neither happens, it must stay None rather than dangle.
    raw_institution_id = str(me.get("institution_id") or "").strip() or None
    institution_id = None
    if raw_institution_id is not None:
        institution = sync_institution(session, raw_institution_id, corpus_token=corpus_token)
        institution_id = institution.id if institution is not None else None

    if user is None:
        user = User(
            name=full_name,
            corpus_username=username,
            email=email,
            institution_id=institution_id,
            institution_name=institution_name,
            role="admin" if should_promote_admin else "intern",
        )
        session.add(user)
        session.flush()
        return user

    user.name = full_name
    user.email = email
    user.institution_id = institution_id
    user.institution_name = institution_name
    if should_promote_admin:
        user.role = "admin"
    session.flush()
    return user


def authenticate_corpus(session: Session, phone: str, password: str) -> tuple[dict[str, Any], User]:
    payload = corpus_service.authenticate(phone, password)
    token = str(payload["access_token"])
    profile = corpus_service.fetch_profile(token)
    user = sync_user_from_corpus(session, profile, corpus_token=token)
    return payload, user


def oauth_config() -> dict[str, str]:
    client_id = os.getenv("GITLAB_CLIENT_ID", "").strip()
    client_secret = os.getenv("GITLAB_CLIENT_SECRET", "").strip()
    redirect_uri = os.getenv("GITLAB_REDIRECT_URI", "").strip()
    if not client_id or not client_secret or not redirect_uri:
        raise AppError(
            "GitLab OAuth app is not configured. Set GITLAB_CLIENT_ID, GITLAB_CLIENT_SECRET, and GITLAB_REDIRECT_URI.",
            status_code=500,
        )
    return {
        "client_id": client_id,
        "client_secret": client_secret,
        "redirect_uri": redirect_uri,
    }


def build_gitlab_authorize_url(state: str | None = None) -> tuple[str, str]:
    config = oauth_config()
    final_state = state or secrets.token_urlsafe(24)
    query = urlencode(
        {
            "client_id": config["client_id"],
            "redirect_uri": config["redirect_uri"],
            "response_type": "code",
            "scope": "read_api read_user openid profile email",
            "state": final_state,
        }
    )
    return f"{DEFAULT_GITLAB_URL}/oauth/authorize?{query}", final_state


def exchange_gitlab_code(code: str) -> dict[str, Any]:
    config = oauth_config()
    try:
        response = requests.post(
            f"{DEFAULT_GITLAB_URL}/oauth/token",
            data={
                "client_id": config["client_id"],
                "client_secret": config["client_secret"],
                "code": code,
                "grant_type": "authorization_code",
                "redirect_uri": config["redirect_uri"],
            },
            timeout=20,
        )
        response.raise_for_status()
    except requests.RequestException as exc:
        detail = str(exc).strip() or type(exc).__name__
        raise UnauthorizedError(f"GitLab OAuth token exchange failed: {detail}") from exc

    payload: dict[str, Any] = response.json()
    if not payload.get("access_token"):
        raise UnauthorizedError("GitLab OAuth token exchange did not return an access token.")
    return payload


def validate_gitlab_access_token(
    base_url: str,
    token: str,
    *,
    is_oauth: bool,
    prefer_rest: bool = False,
) -> dict[str, Any]:
    try:
        user = get_user_from_token(base_url, token, is_oauth=is_oauth, prefer_rest=prefer_rest)
    except Exception as exc:
        detail = str(exc).strip() or type(exc).__name__
        raise UnauthorizedError(f"GitLab authentication failed: {detail}") from exc
    if not isinstance(user, dict):
        raise UnauthorizedError("GitLab authentication failed.")
    return user


def update_gitlab_username_from_session(session: Session, current_user: User, gitlab_user: dict[str, Any]) -> User:
    username = str(gitlab_user.get("username") or "").strip()
    if not username:
        raise ConflictError("GitLab profile did not include a username.")

    existing = session.scalar(select(User).where(User.gitlab_username == username, User.id != current_user.id))
    if existing is not None:
        raise ConflictError("That GitLab username is already linked to another user.")

    current_user.gitlab_username = username
    session.flush()
    return current_user


def gitlab_status_payload(
    current_user: User | None, gitlab_url: str, gitlab_user: dict[str, Any], connected: bool
) -> dict[str, Any]:
    payload = {
        "status": "ok" if connected else "disconnected",
        "connected": connected,
        "gitlab_url": gitlab_url,
        "user": gitlab_user if connected else None,
    }
    if current_user is not None:
        payload["profile"] = user_to_dict(current_user)
    return payload
