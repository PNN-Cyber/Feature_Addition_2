from __future__ import annotations

import logging
import os
import time
import uuid
from contextlib import asynccontextmanager

from fastapi import Depends, FastAPI, Request, status
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from starlette.middleware.base import BaseHTTPMiddleware

# pyrefly: ignore [missing-import]
import app._path  # noqa: F401 — sets up sys.path and loads .env before app imports
from app.dependencies import get_current_user  # pyrefly: ignore [missing-import]

# pyrefly: ignore [missing-import]
from app.routers import (
    auth,
    batches,
    compliance,
    corpus,
    hackathons,
    leaderboard,
    me,
    mentor_access,
    mentor_groups,
    projects,
    selector,
    standup,
    teams,
    users,
    weekly_performance,
)
from internship_activity_tracker.application.exceptions import AppError
from internship_activity_tracker.infrastructure import database as db
from internship_activity_tracker.infrastructure.db_bootstrap import initialize_runtime_database

logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s - %(message)s")
logger = logging.getLogger(__name__)

_EXPECTED_GITLAB_CALLBACK_PATH = "/api/auth/gitlab/callback"


def _build_cors_origins() -> list[str]:
    """Return allowed CORS origins from CORS_ORIGINS plus FRONTEND_URL."""
    origins = [item.strip() for item in os.getenv("CORS_ORIGINS", "").split(",") if item.strip()]
    frontend_url = os.getenv("FRONTEND_URL", "").strip()
    if frontend_url and frontend_url not in origins:
        origins.append(frontend_url)
    if not origins:
        origins = ["http://localhost:5173"]
    return origins


origins = _build_cors_origins()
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


@asynccontextmanager
async def lifespan(app: FastAPI):
    initialize_runtime_database()
    logger.info("Database configured at %s", db.resolve_database_url())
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
    yield


app = FastAPI(
    title="Internship Activity Tracker API",
    version="3.0.0",
    description=(
        "Backend API for tracking intern activity and performance via GitLab and Corpus. "
        "**Authentication:** Log in with `POST /api/corpus/login` first, then connect GitLab via `GET /api/gitlab/login`. "
        "When running with `DEBUG=true`, use the Authorize button to paste tokens directly for Swagger testing."
    ),
    openapi_tags=_TAGS,
    lifespan=lifespan,
)
app.add_middleware(
    CORSMiddleware,
    allow_origins=origins,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
    expose_headers=["Content-Disposition"],
)


class RequestIDMiddleware(BaseHTTPMiddleware):
    """Attach a unique request ID and log request/response timing."""

    async def dispatch(self, request: Request, call_next):
        request_id = request.headers.get("x-request-id") or str(uuid.uuid4())
        request.state.request_id = request_id
        start = time.perf_counter()
        response = await call_next(request)
        elapsed_ms = (time.perf_counter() - start) * 1000
        response.headers["x-request-id"] = request_id
        logger.info(
            "%s %s %s - %.2fms - request_id=%s",
            request.method,
            request.url.path,
            response.status_code,
            elapsed_ms,
            request_id,
        )
        return response


class MaxBodySizeMiddleware(BaseHTTPMiddleware):
    """Reject requests with bodies larger than the configured limit."""

    def __init__(self, app, max_size_bytes: int = 10 * 1024 * 1024):
        super().__init__(app)
        self.max_size_bytes = max_size_bytes

    async def dispatch(self, request: Request, call_next):
        content_length = request.headers.get("content-length")
        if content_length and int(content_length) > self.max_size_bytes:
            return JSONResponse(
                status_code=status.HTTP_413_REQUEST_ENTITY_TOO_LARGE,
                content={"detail": f"Request body exceeds {self.max_size_bytes} bytes"},
            )
        return await call_next(request)


app.add_middleware(RequestIDMiddleware)
app.add_middleware(MaxBodySizeMiddleware, max_size_bytes=int(os.getenv("MAX_BODY_SIZE_BYTES", "10485760")))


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

    app.openapi = _dev_openapi  # type: ignore[method-assign]


@app.exception_handler(AppError)
async def app_error_handler(request: Request, exc: AppError):
    logger.warning("Application error on %s %s: %s", request.method, request.url.path, exc)
    return JSONResponse(status_code=exc.status_code, content={"detail": exc.message})


@app.exception_handler(TimeoutError)
async def timeout_exception_handler(request: Request, exc: TimeoutError):
    logger.warning("Request timed out on %s %s", request.method, request.url.path)
    return JSONResponse(
        status_code=status.HTTP_504_GATEWAY_TIMEOUT,
        content={
            "detail": "The GitLab data fetch timed out. The GitLab server is taking too long to respond. Please try a shorter date range or try again later."
        },
    )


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
app.include_router(mentor_groups.router, prefix="/api/mentor-groups")
app.include_router(hackathons.router, prefix="/api/hackathons")
app.include_router(selector.router, prefix="/api/selector")
app.include_router(standup.router, prefix="/api/standup")
app.include_router(compliance.router, prefix="/api/compliance")
app.include_router(leaderboard.router, prefix="/api/leaderboard")
app.include_router(weekly_performance.router, prefix="/api/weekly-performance")
app.include_router(projects.router, prefix="/api/projects")


@app.get("/api/health")
def health_check():
    """Public health check for load balancers and monitoring."""
    return {
        "status": "ok",
        "gitlab_url": os.getenv("GITLAB_URL", "https://code.swecha.org"),
    }


@app.get("/api/health/auth", dependencies=[Depends(get_current_user)])
def health_check_auth():
    """Authenticated health check that also validates session middleware."""
    return {"status": "ok", "authenticated": True}


@app.exception_handler(404)
async def not_found_handler(request: Request, exc: Exception):
    return JSONResponse(
        status_code=status.HTTP_404_NOT_FOUND,
        content={"detail": f"Resource not found: {request.url.path}"},
    )


@app.get("/", include_in_schema=False)
def root():
    return {
        "message": "Internship Activity Tracker API is running.",
        "docs": "/docs",
        "health": "/api/health",
    }
