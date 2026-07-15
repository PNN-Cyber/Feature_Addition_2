# Internship Activity Tracker — Backend

A FastAPI backend that tracks intern activity and performance by integrating with [Swecha's Corpus](https://corpus.swecha.org) identity platform and a self-hosted GitLab instance. It aggregates GitLab data (commits, merge requests, issues, time logs) and standup records to give mentors and admins a unified view of their interns.

---

## Table of Contents

- [Features](#features)
- [Architecture](#architecture)
- [Data Model](#data-model)
- [API Reference](#api-reference)
- [Environment Variables](#environment-variables)
- [Running Locally](#running-locally)
- [Running with Docker](#running-with-docker)
- [Development](#development)
- [Project Structure](#project-structure)

---

## Features

- **Corpus + GitLab dual authentication** — interns log in with their Corpus (phone/password) credentials; GitLab is connected separately via OAuth to pull activity data.
- **Role-based access control** — three roles: `intern`, `mentor`, `admin`. Mentors see only their assigned batches; admins see everything.
- **Batch & team management** — organise interns into named cohorts (batches) and teams. Full membership history is preserved (joins/leaves are never deleted).
- **GitLab compliance checking** — per-user profile, commit, MR, issue, and pipeline data fetched directly from GitLab and scored for compliance.
- **Real-time batch analytics stream** — SSE stream that pushes per-intern GitLab metrics as they are fetched (profile, commits, or combined).
- **Standup tracking** — daily/weekly standup status and analytics pulled from the Corpus API, with per-session caching and manual refresh.
- **Weekly performance reports** — aggregate a single intern's or a full batch's GitLab activity for any date range.
- **Weekly milestones** — mentors/admins create weekly milestones, assign checklist tasks to interns, and track completion, overdue, at-risk, and deadline metrics.
- **Leaderboard** — rank teams by GitLab activity for mentor/admin dashboards.
- **CSV import** — bulk-import interns from a CSV file into any batch.

---

## Architecture

```
┌─────────────────────────────────────────────────────────────┐
│  FastAPI app  (app/)                                        │
│  ┌──────────┐  ┌──────────┐  ┌──────────┐  ┌───────────┐  │
│  │  routers │→ │ schemas  │  │ session  │  │   deps    │  │
│  └────┬─────┘  └──────────┘  └──────────┘  └───────────┘  │
│       │                                                     │
│  ┌────▼──────────────────────────────────────────────────┐  │
│  │  Application layer  (src/.../application/)            │  │
│  │  auth, batch, compliance, leaderboard, standup,       │  │
│  │  team, user, weekly_performance services              │  │
│  └────┬──────────────────────────────────────────────────┘  │
│       │                                                     │
│  ┌────▼──────────────────────────────────────────────────┐  │
│  │  Infrastructure layer  (src/.../infrastructure/)      │  │
│  │  ┌───────────────┐  ┌─────────────────────────────┐   │  │
│  │  │  Postgres / ORM│  │  GitLab REST + GraphQL APIs │   │  │
│  │  └───────────────┘  └─────────────────────────────┘   │  │
│  └───────────────────────────────────────────────────────┘  │
└─────────────────────────────────────────────────────────────┘
         ↕                               ↕
   Corpus API                      GitLab instance
 (auth, standups)          (code.swecha.org by default)
```

The codebase follows a layered architecture:

| Layer | Path | Responsibility |
|---|---|---|
| Web (routers) | `app/routers/` | HTTP routing, request/response serialisation |
| Application | `src/.../application/` | Business logic, orchestration between services |
| Domain | `src/.../domain/` | Core auth abstractions (Corpus, GitLab) |
| Infrastructure | `src/.../infrastructure/` | GitLab API client, SQLAlchemy ORM models, database |
| Services | `src/.../services/` | Specialised utilities (batch compliance, issue metrics, weekly aggregator) |

---

## Data Model

```
batches         — internship cohorts (e.g. "Summer 2025")
teams           — teams within a batch; globally unique names
users           — intern / mentor / admin accounts
team_memberships — full join/leave history (rows are never deleted)
mentor_batches  — many-to-many: which batches a mentor can access
milestones      — weekly/date-range goals for a batch or team
milestone_tasks — checklist items assigned to interns
```

**User roles**

| Role | Can see |
|---|---|
| `intern` | Own data only |
| `mentor` | Their assigned batches |
| `admin` | Everything |

---

## API Reference

Interactive docs are available at `/docs` (Swagger UI) when the server is running.

| Prefix | Tag | Description |
|---|---|---|
| `POST /api/corpus/login` | Auth | Log in with Corpus phone + password |
| `POST /api/corpus/logout` | Auth | Clear the session |
| `GET /api/session` | Auth | Current session state |
| `GET /api/gitlab/login` | Auth | Initiate GitLab OAuth flow |
| `GET /api/auth/gitlab/callback` | Auth | GitLab OAuth callback |
| `GET /api/gitlab/status` | Auth | GitLab connection status |
| `GET /api/me` | Me | Current user profile |
| `PATCH /api/me` | Me | Update own profile |
| `PATCH /api/me/batch` | Me | Self-assign to a batch |
| `GET /api/me/team` | Me | Own team and teammates |
| `GET/POST /api/batches/` | Batches | List / create batches |
| `PATCH/DELETE /api/batches/{id}` | Batches | Update / delete batch |
| `POST /api/batches/resolve-projects` | Batches | Resolve GitLab project paths to IDs |
| `GET /api/batches/stream` | Batches | SSE stream of per-intern GitLab analytics |
| `GET/POST /api/teams/` | Teams | List / create teams |
| `GET/PATCH/DELETE /api/teams/{id}` | Teams | Get / update / delete team |
| `POST /api/teams/{id}/users` | Teams | Add member to team |
| `DELETE /api/teams/{id}/users/{uid}` | Teams | Remove member from team |
| `GET/POST /api/users/` | Users | List / create users |
| `POST /api/users/import/{batch_id}` | Users | Bulk import from CSV |
| `GET/PATCH/DELETE /api/users/{id}` | Users | Get / update / delete user |
| `GET /api/compliance/users/{username}` | Compliance | Preferred all-in-one compliance payload for a GitLab user |
| `GET /api/compliance/users/{username}/profile` | Compliance | Profile metadata only; kept for targeted refreshes |
| `GET /api/compliance/users/{username}/commits` | Compliance | Commit list with date filters; kept for targeted refreshes |
| `GET /api/compliance/users/{username}/profile-readme` | Compliance | Profile README existence and URL |
| `GET /api/compliance/users/{username}/corpus-files` | Compliance | Corpus media buckets for the mapped user |
| `GET /api/leaderboard/teams` | Leaderboard | Teams list for leaderboard (mentor/admin) |
| `POST /api/leaderboard/analyze` | Leaderboard | Analyse teams' GitLab activity |
| `GET /api/standup` | Standup | Standup overview for the current user's scope |
| `GET /api/standup/status/daily` | Standup | Daily team standup status |
| `GET /api/standup/status/weekly` | Standup | Weekly team standup status |
| `GET /api/standup/analytics` | Standup | Standup analytics for a date range |
| `POST /api/standup/refresh` | Standup | Invalidate standup session cache |
| `GET /api/standup/users/search` | Standup | Search users for standup lookup |
| `GET /api/standup/verify/interns/{username}` | Standup | Verify a specific intern's standup for a date |
| `GET /api/standup/users/{username}/audios` | Standup | Standup audio recordings for a user |
| `POST /api/weekly-performance/single` | Weekly Performance | Weekly activity for the logged-in intern |
| `POST /api/weekly-performance/batch` | Weekly Performance | Weekly activity for a list of interns (mentor/admin) |
| `GET/POST /api/milestones/` | Milestones | List / create weekly milestones |
| `GET/PUT/DELETE /api/milestones/{id}` | Milestones | Get / update / delete milestone |
| `PATCH /api/milestones/{id}/close` | Milestones | Close a milestone |
| `GET/POST /api/milestones/{id}/tasks` | Milestones | List / create checklist tasks |
| `PUT/DELETE /api/tasks/{id}` | Milestones | Update / delete checklist task |
| `PATCH /api/tasks/{id}/status` | Milestones | Change task status (`pending`, `in_progress`, `completed`) |
| `GET /api/dashboard/milestones` | Milestones | Milestone totals, weekly progress, and intern performance summary |
| `GET /api/selector` | Selector | Scoped tree of batches/teams/users for UI dropdowns |
| `GET /api/health` | — | Health check (requires auth) |

### Weekly Milestones

Milestones are managed by mentors and admins. Mentors can manage milestones only for batches assigned to them; admins can manage all batches. Interns can view visible milestones and update the status of tasks assigned to them.

Milestone validation prevents empty titles, invalid milestone/task statuses, due dates before start dates, team/batch mismatches, task assignment outside the milestone scope, and duplicate milestone titles for the same batch/team/week.

Progress metrics are calculated automatically:

| Metric | Rule |
|---|---|
| `completion_percentage` | `completed_tasks / total_tasks * 100`, rounded to whole percentages |
| `On Time` | All tasks completed and latest completion is on/before milestone due date |
| `Late` | All tasks completed but latest completion is after the due date |
| `Overdue` | Today is after `due_date` and the milestone is not fully complete |
| `At Risk` | Due date is within 2 days and completion is below 70% |
| `On Track` | None of the risk/deadline conditions apply |

Example dashboard response:

```json
{
  "total_milestones": 4,
  "open_milestones": 3,
  "closed_milestones": 1,
  "overdue_milestones": 1,
  "completion_percentage": 80,
  "weekly_progress": [
    {
      "week_number": 1,
      "start_date": "2026-07-06",
      "due_date": "2026-07-12",
      "completed_tasks": 4,
      "total_tasks": 5,
      "completion_percentage": 80
    }
  ],
  "intern_performance": [
    {
      "intern_id": 5,
      "intern_name": "Alice Intern",
      "completed_tasks": 4,
      "total_tasks": 5,
      "completion_percentage": 80,
      "deadline_status": "On Track",
      "overdue": false
    }
  ]
}
```

Screenshots are not included because this repository contains the backend API only.

---

## Environment Variables

Create a `.env` file in the project root. All variables are optional unless marked required.

| Variable | Default | Description |
|---|---|---|
| `CORPUS_BASE_URL` | `https://api.corpus.swecha.org` | Corpus API base URL |
| `GITLAB_URL` | `https://code.swecha.org` | GitLab instance URL |
| `GITLAB_TOKEN` | — | Fallback GitLab personal access token (used when no user session token is present) |
| `GITLAB_CLIENT_ID` | — | **(Required for OAuth)** GitLab OAuth application client ID |
| `GITLAB_CLIENT_SECRET` | — | **(Required for OAuth)** GitLab OAuth application client secret |
| `GITLAB_REDIRECT_URI` | — | Must end with `/api/auth/gitlab/callback` |
| `FRONTEND_URL` | `http://localhost:5173` | Redirected to after successful GitLab OAuth |
| `CORS_ORIGINS` | `http://localhost:5173` | Comma-separated list of allowed CORS origins |
| `DATABASE_URL` | — | **(Required)** PostgreSQL SQLAlchemy URL (e.g. `postgresql+psycopg://user:pass@localhost:5432/dbname`). Alembic migrations run automatically on every startup. |
| `DEBUG` | `false` | Set to `true` to enable header-based auth in Swagger UI — **never enable in production** |
| `PORT` | `8000` | Port the server listens on |
| `HOST` | `0.0.0.0` | Bind address |

---

## Running Locally

**Prerequisites:** Python 3.13+, [uv](https://docs.astral.sh/uv/), PostgreSQL 14+

```bash
# Install dependencies
uv sync

# Copy and fill in the environment file
cp .env.example .env   # set DATABASE_URL and other required values

# Start the development server (runs Alembic migrations, then uvicorn)
bash scripts/dev_server.sh
```

`DATABASE_URL` must point to a running Postgres instance (e.g. `postgresql+psycopg://postgres:password@localhost:5432/intern_tracker`). The dev server runs Alembic migrations automatically on startup, so no manual `alembic upgrade head` step is needed.

The API will be available at `http://localhost:8080` and the Swagger docs at `http://localhost:8080/docs`.

---

## Running with Docker

```bash
# Build and start
docker compose up --build

# Run in background
docker compose up -d
```

The container runs Alembic migrations automatically before starting the API — no manual migration step is required. `DATABASE_URL` must be set to a reachable Postgres instance; the `docker-compose.yml` already wires this to the bundled `postgres` service.

The `PORT` environment variable controls the host port (default `8000`).

---

## Development

```bash
# Install dev dependencies
uv sync --group dev

# Run tests
uv run pytest

# Run tests with coverage
uv run pytest --cov

# Lint + format
uv run ruff check .
uv run ruff format --check

# Type check (pyrefly)
uv run pyrefly

# Pre-commit (all checks above in one command)
uv run pre-commit run --all-files
```

### Testing with Swagger UI

The normal auth flow requires two separate steps — a Corpus login (cookie-based session) and a GitLab OAuth redirect — which makes testing in Swagger UI awkward. When `DEBUG=true`, the server activates header-based auth that skips both flows.

**Step 1 — Enable dev mode**

Make sure your `.env` has:

```
DEBUG=true
```

**Step 2 — Get your Corpus token**

Call `POST /api/corpus/login` in Swagger with your phone and password. The response body contains `access_token`. When `DEBUG=true`, the server also echoes it in the `X-Corpus-Token` response header so it is easy to copy from the "Response headers" panel.

**Step 3 — Get your GitLab Personal Access Token**

Go to your GitLab profile → Access Tokens (or `https://code.swecha.org/-/profile/personal_access_tokens`) and create a token with `read_api` and `read_user` scopes.

**Step 4 — Authorize in Swagger**

Click the **Authorize** button at the top of `/docs`. You will see two fields:

| Field | Value |
|---|---|
| `CorpusToken (X-Corpus-Token)` | The `access_token` from Step 2 |
| `GitlabToken (X-Gitlab-Token)` | The Personal Access Token from Step 3 |

Once saved, Swagger sends both headers automatically on every request. No OAuth redirect or cookie is needed.

> **Note:** `X-Corpus-Token` and `X-Gitlab-Token` are only honoured by the server when `DEBUG=true`. In production (`DEBUG=false` or unset) these headers are ignored and only the normal session-based auth works.

---
### Seeding data

```bash
# Seed the ICFAI 2026 roster into the running PostgreSQL container
docker exec intern-activity-tracker-api-1 python scripts/seed.py

# Preview what will be seeded without writing to the DB
docker exec intern-activity-tracker-api-1 python scripts/seed.py --dry-run

# Outside Docker (uses DATABASE_URL from .env)
.venv/bin/python scripts/seed.py
```

---

## Project Structure

```
intern-activity-tracker/
├── app/                         # FastAPI entry point and web layer
│   ├── main.py                  # App factory, middleware, router registration
│   ├── dependencies.py          # FastAPI dependency injectors (auth, DB, GitLab client)
│   ├── session_store.py         # In-memory per-request session management
│   ├── routers/                 # One file per API tag
│   │   ├── auth.py              # Corpus login/logout, GitLab OAuth
│   │   ├── batches.py           # Batch CRUD + SSE analytics stream
│   │   ├── compliance.py        # Per-user GitLab compliance detail
│   │   ├── leaderboard.py       # Team leaderboard analysis
│   │   ├── me.py                # Authenticated user's own profile/team
│   │   ├── mentor_access.py     # (Deprecated) mentor batch assignments
│   │   ├── selector.py          # Scoped batch/team/user tree for UI
│   │   ├── standup.py           # Standup status, analytics, and audio
│   │   ├── teams.py             # Team CRUD + membership management
│   │   ├── users.py             # User CRUD + CSV import
│   │   └── weekly_performance.py # Weekly GitLab activity reports
│   └── schemas/                 # Pydantic request/response models
│
├── src/internship_activity_tracker/
│   ├── application/             # Business logic services
│   │   ├── auth_service.py      # Corpus auth, GitLab OAuth token exchange
│   │   ├── batch_service.py     # Batch CRUD rules
│   │   ├── batch_analytics_service.py  # SSE streaming analytics
│   │   ├── compliance_service.py       # GitLab compliance orchestration
│   │   ├── leaderboard_service.py      # Team ranking logic
│   │   ├── standup_service.py          # Standup aggregation + Corpus calls
│   │   ├── team_service.py             # Team + membership operations
│   │   ├── user_service.py             # User CRUD + role rules
│   │   └── weekly_performance_service.py
│   ├── domain/auth/             # Core auth port definitions
│   │   ├── corpus_service.py    # Corpus API calls (login, /me)
│   │   └── gitlab_service.py    # GitLab token validation
│   ├── infrastructure/
│   │   ├── models.py            # SQLAlchemy ORM: Batch, Team, User, TeamMembership, MentorBatch
│   │   ├── database.py          # SQLite engine + session factory
│   │   └── gitlab/              # GitLab API client (REST + GraphQL)
│   │       ├── client.py        # GitLabClient — base HTTP wrapper
│   │       ├── commits.py       # Commit fetching
│   │       ├── merge_requests.py
│   │       ├── issues.py
│   │       ├── timelogs.py
│   │       ├── pipeline_checker.py
│   │       ├── graphql_client.py + graphql_queries.py
│   │       └── ...
│   └── services/
│       ├── batch/               # Batch compliance checks + export
│       ├── issues/              # Issue metrics
│       ├── profile/             # User profile utilities
│       ├── roster_service.py    # Corpus → local user sync
│       └── weekly_performance/  # Weekly aggregation models
│
├── scripts/
│   └── seed.py                  # Seed PostgreSQL DB with ICFAI 2026 roster
├── tests/                       # pytest test suite
├── Dockerfile
├── docker-compose.yml
├── entrypoint.sh
└── pyproject.toml
```

---

## License

GNU Affero General Public License v3.0 — see [LICENSE](LICENSE) for details.
