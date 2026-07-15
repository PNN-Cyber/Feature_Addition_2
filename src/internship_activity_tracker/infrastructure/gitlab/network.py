import logging
import os
from typing import Any, Dict, List, Union

import msgspec

try:
    import glabflow
    from glabflow.graphql.builder import query as build_query
except Exception:  # pragma: no cover - optional dependency for local dev paths
    glabflow = None
    build_query = None

from .bridge import run_on_loop as _run_sync

logger = logging.getLogger(__name__)
DEFAULT_TIMEOUT = 15

_JSON_DECODER = msgspec.json.Decoder()


def _decode(raw: Any) -> Union[Dict[Any, Any], List[Any]]:
    if isinstance(raw, (dict, list)):
        return raw
    if isinstance(raw, (bytes, bytearray)):
        try:
            val = _JSON_DECODER.decode(raw)
            if isinstance(val, (dict, list)):
                return val
            return {}
        except Exception:
            return {}
    return {}


def _describe_exc(exc: Exception) -> str:
    message = str(exc).strip()
    return message or type(exc).__name__


def _normalize_rest_user(user: dict[str, Any]) -> dict[str, Any]:
    return {
        "id": user.get("id"),
        "username": user.get("username"),
        "name": user.get("name"),
        "avatar_url": user.get("avatar_url"),
        "web_url": user.get("web_url"),
        "public_email": user.get("public_email") or "",
        "email": user.get("email") or user.get("public_email") or "",
        "created_at": user.get("created_at"),
        "state": user.get("state"),
    }


def get_user_from_token(base_url: str, token: str, *, is_oauth: bool = False, prefer_rest: bool = False):
    """
    Fetch authenticated user using glabflow-native GraphQL query, then fallback to REST.
    """
    if glabflow is None or build_query is None:
        raise RuntimeError("glabflow is not available; GitLab OAuth validation is disabled in this environment.")

    async def _fetch_graphql():
        async with glabflow.Client(  # pyrefly: ignore [missing-attribute]
            base_url=base_url.rstrip("/"),
            token=token,
            auth_type="bearer" if is_oauth else "token",
            timeout=DEFAULT_TIMEOUT,
            ssl=os.environ.get("GITLAB_SSL_VERIFY", "True").lower() in ("true", "1", "t"),
        ) as gl:
            gql = glabflow.graphql.GraphQLClient(gl)  # pyrefly: ignore [missing-attribute]
            q = _build_current_user_query()
            data = await gql.execute(str(q))
            node = data.get("currentUser") or {}
            if node.get("username"):
                return {
                    "id": node.get("id"),
                    "username": node.get("username"),
                    "name": node.get("name"),
                    "avatar_url": node.get("avatarUrl"),
                    "web_url": node.get("webUrl"),
                    "public_email": node.get("publicEmail") or "",
                    "email": node.get("publicEmail") or "",
                    "created_at": node.get("createdAt"),
                    "state": node.get("state"),
                }
            raise Exception("Authentication failed or user not found via GraphQL.")

    async def _fetch_rest():
        api_base = base_url.rstrip("/") + "/api/v4"
        async with glabflow.Client(  # pyrefly: ignore [missing-attribute]
            base_url=api_base,
            token=token,
            auth_type="bearer" if is_oauth else "token",
            timeout=DEFAULT_TIMEOUT,
            ssl=os.environ.get("GITLAB_SSL_VERIFY", "True").lower() in ("true", "1", "t"),
        ) as gl:
            raw = await gl.get("/user")
            user = _decode(raw)
            if user and isinstance(user, dict):
                return _normalize_rest_user(user)
            raise Exception("Authentication failed or user not found.")

    if prefer_rest:
        try:
            return _run_sync(_fetch_rest())
        except Exception as exc:
            logger.warning(
                "[glabflow/REST/User] get_user_from_token failed, falling back to GraphQL: %s", _describe_exc(exc)
            )
        return _run_sync(_fetch_graphql())

    try:
        return _run_sync(_fetch_graphql())
    except Exception as exc:
        logger.warning("[glabflow/GQL/User] get_user_from_token failed, falling back to REST: %s", _describe_exc(exc))

    return _run_sync(_fetch_rest())


def get_user_groups(base_url: str, token: str):
    """
    Fetch groups where authenticated user has membership.
    """

    async def _fetch():
        api_base = base_url.rstrip("/") + "/api/v4"
        result = []
        async with glabflow.Client(  # pyrefly: ignore [missing-attribute]
            base_url=api_base,
            token=token,
            timeout=DEFAULT_TIMEOUT,
            ssl=os.environ.get("GITLAB_SSL_VERIFY", "True").lower() in ("true", "1", "t"),
        ) as gl:
            async for raw_page in gl.paginate("/groups", membership="true", per_page=100):
                page = _decode(raw_page)
                if isinstance(page, list):
                    result.extend(page)
        return result

    return _run_sync(_fetch())


def validate_token(base_url: str, token: str, *, is_oauth: bool = False) -> bool:
    """
    Returns True if token is valid.
    """
    try:
        get_user_from_token(base_url, token, is_oauth=is_oauth)
        return True
    except Exception:
        return False


def _build_current_user_query():
    """Build a conservative CurrentUser query compatible with older GitLab GraphQL schemas."""
    q = build_query("GetCurrentUser").field("currentUser")  # pyrefly: ignore [not-callable]
    for field_name in (
        "id",
        "username",
        "name",
        "avatarUrl",
        "webUrl",
        "publicEmail",
        "createdAt",
        "state",
    ):
        q.field(field_name)
    return q.build()
