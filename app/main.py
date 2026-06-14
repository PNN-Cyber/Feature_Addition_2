from __future__ import annotations

import logging
import os
import sys

try:
    from dotenv import load_dotenv
except Exception:  # pragma: no cover - optional at import time

    def load_dotenv(*_args, **_kwargs):
        return False


from fastapi import Depends, FastAPI, Request, status
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse

_BACKEND_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
_SRC_DIR = os.path.join(_BACKEND_DIR, "src")
for _path in (_BACKEND_DIR, _SRC_DIR):
    if _path not in sys.path:
        sys.path.insert(0, _path)

load_dotenv(os.path.join(_BACKEND_DIR, ".env"), override=True)

_EXPECTED_GITLAB_CALLBACK_PATH = "/api/auth/gitlab/callback"

from app.dependencies import get_current_user, get_gitlab_identity  # noqa: E402
from app.routers import (  # noqa: E402
    auth,
    batches,
    compliance,
    corpus,
    leaderboard,
    me,
    mentor_access,
    selector,
    standup,
    teams,
    users,
    weekly_performance,
)
from internship_activity_tracker.application.exceptions import AppError  # noqa: E402
from internship_activity_tracker.infrastructure import database as db  # noqa: E402

logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s - %(message)s")
logger = logging.getLogger(__name__)

origins = [item.strip() for item in os.getenv("CORS_ORIGINS", "http://localhost:5173").split(",") if item.strip()]

_IS_DEV = os.getenv("DEBUG", "false").lower() in ("true", "1")

_TAGS = [
    {
        "name": "Auth",
        "description": "Corpus login/logout and GitLab OAuth flow. Start here — every other endpoint requires Corpus auth.",
    },
    {"name": "Me", "description": "The currently logged-in user's own profile, batch, and team."},
    {
        "name": "Batches",
        "description": "Manage internship cohorts (batches). Includes the live SSE analytics stream for batch-level GitLab data.",
    },
    {"name": "Teams", "description": "Create and manage teams within batches, and control team membership."},
    {"name": "Users", "description": "User management — create, update, delete, and bulk-import interns and mentors."},
    {
        "name": "Compliance",
        "description": "Per-user GitLab compliance reports — commits, MRs, issues, and quality metric checks.",
    },
    {"name": "Leaderboard", "description": "Rank teams by their GitLab activity score (commits, MRs, issues)."},
    {
        "name": "Standup",
        "description": "Standup submission tracking and audio recordings pulled from the Corpus platform.",
    },
    {
        "name": "Weekly Performance",
        "description": "Weekly GitLab activity reports for individual interns or an entire batch.",
    },
    {"name": "Selector", "description": "Scoped batch/team/user tree used by the frontend to populate dropdowns."},
]

app = FastAPI(
    title="Internship Activity Tracker API",
    version="3.0.0",
    description=(
        "Backend API for tracking intern activity and performance via GitLab and Corpus. "
        "**Authentication:** Log in with `POST /api/corpus/login` first, then connect GitLab via `GET /api/gitlab/login`. "
        "When running with `DEBUG=true`, use the Authorize button to paste tokens directly for Swagger testing."
    ),
    openapi_tags=_TAGS,
)
app.add_middleware(
    CORSMiddleware,
    allow_origins=origins,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
    expose_headers=["Content-Disposition"],
)


if _IS_DEV:
    from fastapi.openapi.utils import get_openapi

    def _dev_openapi():
        if app.openapi_schema:
            return app.openapi_schema
        schema = get_openapi(title=app.title, version=app.version, routes=app.routes)
        schema.setdefault("components", {}).setdefault("securitySchemes", {}).update(
            {
                "CorpusToken": {
                    "type": "apiKey",
                    "in": "header",
                    "name": "X-Corpus-Token",
                    "description": "Dev only — paste the token returned by POST /api/corpus/login",
                },
                "GitlabToken": {
                    "type": "apiKey",
                    "in": "header",
                    "name": "X-Gitlab-Token",
                    "description": "Dev only — paste your GitLab Personal Access Token",
                },
            }
        )
        for path_item in schema.get("paths", {}).values():
            for operation in path_item.values():
                if isinstance(operation, dict):
                    operation.setdefault("security", [{"CorpusToken": [], "GitlabToken": []}])
        app.openapi_schema = schema
        return schema

    app.openapi = _dev_openapi


@app.on_event("startup")
def startup_event():
    db.init_db()
    logger.info("SQLite database initialised at %s", db._DB_URL)
    gitlab_client_id = os.getenv("GITLAB_CLIENT_ID", "").strip()
    gitlab_client_secret = os.getenv("GITLAB_CLIENT_SECRET", "").strip()
    gitlab_redirect_uri = os.getenv("GITLAB_REDIRECT_URI", "").strip()
    logger.info(
        "GitLab OAuth config loaded client_id=%s client_secret=%s redirect_uri=%s",
        bool(gitlab_client_id),
        bool(gitlab_client_secret),
        gitlab_redirect_uri or "<missing>",
    )
    if gitlab_redirect_uri and not gitlab_redirect_uri.endswith(_EXPECTED_GITLAB_CALLBACK_PATH):
        logger.warning(
            "GitLab OAuth redirect URI should end with %s but is %s",
            _EXPECTED_GITLAB_CALLBACK_PATH,
            gitlab_redirect_uri,
        )


@app.exception_handler(AppError)
async def app_error_handler(request: Request, exc: AppError):
    logger.warning("Application error on %s %s: %s", request.method, request.url.path, exc)
    return JSONResponse(status_code=exc.status_code, content={"detail": exc.message})


@app.exception_handler(Exception)
async def unhandled_exception_handler(request: Request, exc: Exception):
    logger.exception("Unhandled exception on %s %s", request.method, request.url.path)
    return JSONResponse(
        status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
        content={"detail": f"Internal server error: {type(exc).__name__}: {exc}"},
    )


app.include_router(auth.router, prefix="/api")
app.include_router(corpus.router, prefix="/api/corpus")
app.include_router(me.router, prefix="/api/me")
app.include_router(batches.router, prefix="/api/batches")
app.include_router(teams.router, prefix="/api/teams")
app.include_router(users.router, prefix="/api/users")
app.include_router(mentor_access.router, prefix="/api/mentor-access")
app.include_router(selector.router, prefix="/api/selector")
app.include_router(standup.router, prefix="/api/standup")
app.include_router(compliance.router, prefix="/api/compliance")
app.include_router(leaderboard.router, prefix="/api/leaderboard")
app.include_router(weekly_performance.router, prefix="/api/weekly-performance")


@app.get("/api/health")
def health_check(
    current_user=Depends(get_current_user),
    gitlab_user=Depends(get_gitlab_identity),
):
    return {
        "status": "ok",
        "connected": True,
        "gitlab_url": os.getenv("GITLAB_URL", "https://code.swecha.org"),
        "role": current_user.role,
        "user": {
            "id": gitlab_user.get("id"),
            "username": gitlab_user.get("username"),
            "name": gitlab_user.get("name"),
            "avatar_url": gitlab_user.get("avatar_url"),
        },
    }


@app.get("/", include_in_schema=False)
def root():
    return {
        "message": "Internship Activity Tracker API is running.",
        "docs": "/docs",
        "health": "/api/health",
    }
