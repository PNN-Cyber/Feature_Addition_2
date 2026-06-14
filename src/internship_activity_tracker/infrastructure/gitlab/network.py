import logging
import os
from typing import Any, Dict, List, Union

import aiohttp
import glabflow
import msgspec

from internship_activity_tracker.infrastructure.gitlab.graphql_queries import GQL_CURRENT_USER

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


def get_user_from_token(base_url: str, token: str, *, is_oauth: bool = False):
    """
    Fetch authenticated user using GraphQL first, then fallback to REST.
    """

    async def _fetch_graphql():
        ssl_verify = os.environ.get("GITLAB_SSL_VERIFY", "True").lower() in ("true", "1", "t")
        connector = aiohttp.TCPConnector(ssl=ssl_verify)
        headers = (
            {"Content-Type": "application/json", "Authorization": f"Bearer {token}"}
            if is_oauth
            else {"Content-Type": "application/json", "PRIVATE-TOKEN": token}
        )
        timeout = aiohttp.ClientTimeout(sock_connect=10, sock_read=DEFAULT_TIMEOUT)
        async with aiohttp.ClientSession(timeout=timeout, connector=connector) as session:
            endpoint = f"{base_url.rstrip('/')}/api/graphql"
            async with session.post(endpoint, json={"query": GQL_CURRENT_USER}, headers=headers) as resp:
                resp.raise_for_status()
                result: dict = await resp.json(content_type=None)
                data = result.get("data") or {}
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

    try:
        return _run_sync(_fetch_graphql())
    except Exception as exc:
        logger.warning("[GraphQL/User] get_user_from_token failed, falling back to REST: %s", exc)

    async def _fetch_rest():
        api_base = base_url.rstrip("/") + "/api/v4"
        async with glabflow.Client(
            base_url=api_base,
            token=token,
            auth_type="bearer" if is_oauth else "token",
            timeout=DEFAULT_TIMEOUT,
            ssl=os.environ.get("GITLAB_SSL_VERIFY", "True").lower() in ("true", "1", "t"),
        ) as gl:
            raw = await gl.get("/user")
            user = _decode(raw)
            if user and isinstance(user, dict):
                return user
            raise Exception("Authentication failed or user not found.")

    return _run_sync(_fetch_rest())


def get_user_groups(base_url: str, token: str):
    """
    Fetch groups where authenticated user has membership.
    """

    async def _fetch():
        api_base = base_url.rstrip("/") + "/api/v4"
        result = []
        async with glabflow.Client(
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
