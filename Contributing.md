# Contributing

Thank you for contributing to the Internship Activity Tracker backend.

## Local setup

Prerequisites: Python 3.13+, [uv](https://docs.astral.sh/uv/), and PostgreSQL 14+ (or Docker).

```bash
uv sync --group dev
Copy-Item .env.example .env
```

Set `DATABASE_URL` in `.env`. For GitLab OAuth work, also configure the GitLab OAuth variables described in `.env.example`.

Start the API locally with:

```bash
bash scripts/dev_server.sh
```

Alternatively, start the full stack:

```bash
git submodule update --init --recursive
docker compose up --build
```

## Development guidelines

- Keep HTTP request handling in `app/routers/` and business logic in `src/internship_activity_tracker/application/`.
- Put persistence and external-service integration in `infrastructure/`; do not call GitLab or Corpus directly from routers.
- Add or update tests in `tests/` for changed behaviour.
- Use type hints and follow the existing Ruff formatting rules.
- Do not commit `.env`, access tokens, passwords, or other secrets.
- Include an Alembic migration for database schema changes.

## Checks before submitting

```bash
uv run pytest
uv run ruff check .
uv run ruff format --check
uv run pyrefly
uv run pre-commit run --all-files
```

Run the checks relevant to your change at minimum; run the full suite before opening a merge request when practical.

## Pre-commit setup

Pre-commit runs the repository's configured quality checks before each local commit. Set it up once after installing the development dependencies:

```bash
pre-commit install
uv sync --group dev
uv run pre-commit install
```

After installation, `git commit` automatically runs the configured hooks. If a hook makes formatting changes, review them, stage the updated files, and commit again.

Run the hooks manually across the whole repository when preparing a merge request:

```bash
uv run pre-commit run --all-files
```

To run hooks only against files currently staged for a commit:

```bash
uv run pre-commit run
```

If hook environments need to be rebuilt after dependency or hook configuration changes, clean and reinstall them:

```bash
uv run pre-commit clean
uv run pre-commit install
```

Do not use `git commit --no-verify` to bypass checks except in an emergency, and document the reason in the merge request.

## Merge requests

- Use a clear title that describes the outcome.
- Explain what changed, why, and how it was tested.
- Link the related issue when one exists.
- Call out configuration, migration, API, or frontend-impacting changes explicitly.
- Keep merge requests focused; submit separate changes for unrelated cleanup.

## Reporting bugs

Include reproduction steps, expected and actual results, logs with secrets removed, deployment details, and the relevant API endpoint or UI flow.
