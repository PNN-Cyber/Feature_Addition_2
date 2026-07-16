# Agent Guide

This file provides working conventions for coding agents and maintainers in this repository.

## Repository overview

- `app/`: FastAPI entry point, routers, request dependencies, session handling, and Pydantic schemas.
- `src/internship_activity_tracker/application/`: use-case and business-logic services.
- `src/internship_activity_tracker/domain/`: core abstractions, including authentication ports.
- `src/internship_activity_tracker/infrastructure/`: SQLAlchemy models, database setup, and GitLab clients.
- `src/internship_activity_tracker/services/`: specialised metric and aggregation utilities.
- `alembic/`: database migration environment and revisions.
- `tests/`: pytest suite.

## Change conventions

- Keep routers thin: validate HTTP input, call application services, and return schemas.
- Put authorization rules and orchestration in application services.
- Keep external API and database details behind infrastructure modules.
- Preserve the role model: interns access their data, mentors access assigned batches, and admins access all data.
- Do not expose or log Corpus tokens, GitLab tokens, OAuth secrets, passwords, or `.env` values.
- Update tests when behaviour changes and add Alembic migrations for schema changes.

## Commands

```bash
uv sync --group dev
uv run pytest
uv run ruff check .
uv run ruff format --check
uv run pyrefly
uv run pre-commit run --all-files
```

For local service startup, copy `.env.example` to `.env`, set `DATABASE_URL`, then run `bash scripts/dev_server.sh`. For the full stack, initialise the frontend submodule and run `docker compose up --build`.

## Before handing off a change

1. Inspect the diff and avoid unrelated edits.
2. Run focused tests and static checks appropriate to the change.
3. State any checks not run and any required environment or migration steps.
4. Do not modify generated lockfiles or submodule references unless the task requires it.
