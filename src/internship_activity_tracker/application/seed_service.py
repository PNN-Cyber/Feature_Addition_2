from __future__ import annotations

from dataclasses import dataclass
from datetime import date, datetime

from sqlalchemy import select
from sqlalchemy.orm import Session

from internship_activity_tracker.infrastructure.models import Batch, Team, TeamMembership, User

DEFAULT_BATCH_NAME = "Local Test Batch"


@dataclass(slots=True)
class SeedStats:
    batch_created: bool = False
    teams_created: int = 0
    users_created: int = 0
    users_skipped: int = 0


def _parse_date(value: str) -> str:
    """Convert M/D/YYYY or YYYY-MM-DD to YYYY-MM-DD."""
    if not value:
        return date.today().isoformat()
    value = value.strip()
    if "-" in value:
        return value
    try:
        return datetime.strptime(value, "%m/%d/%Y").date().isoformat()
    except ValueError:
        return date.today().isoformat()


def seed_frontend_csvs(
    session: Session,
    *,
    batch_name: str = DEFAULT_BATCH_NAME,
    team_change_enabled: bool = True,
) -> SeedStats:
    stats = SeedStats()
    batch = session.scalar(select(Batch).where(Batch.name == batch_name))
    if batch is None:
        batch = Batch(
            name=batch_name,
            date=date.today().isoformat(),
            start_date=None,
            end_date=None,
            team_change_enabled=team_change_enabled,
        )
        session.add(batch)
        session.flush()
        stats.batch_created = True
    return stats


def seed_intern_roster(
    session: Session,
    *,
    batch_name: str,
    batch_start_date: str | None = None,
    batch_end_date: str | None = None,
    team_change_enabled: bool = True,
    intern_rows: list[dict],
) -> SeedStats:
    """
    Seed a batch, its teams, and interns from a list of row dicts.

    Each row must have: team_name, name, gitlab_username, corpus_username,
    global_username, global_email, date_of_joining, college_name.

    Idempotent: skips existing corpus_usernames and teams.
    """
    stats = SeedStats()

    # 1. Batch
    batch = session.scalar(select(Batch).where(Batch.name == batch_name))
    if batch is None:
        batch = Batch(
            name=batch_name,
            date=date.today().isoformat(),
            start_date=batch_start_date,
            end_date=batch_end_date,
            team_change_enabled=team_change_enabled,
        )
        session.add(batch)
        session.flush()
        stats.batch_created = True

    # 2. Teams — deduplicate by name
    team_cache: dict[str, Team] = {}
    seen_team_names: set[str] = set()
    for row in intern_rows:
        tname = row.get("team_name", "").strip()
        if not tname or tname in seen_team_names:
            continue
        seen_team_names.add(tname)
        team = session.scalar(select(Team).where(Team.name == tname))
        if team is None:
            team = Team(
                name=tname,
                batch_id=batch.id,
                start_date=batch_start_date or date.today().isoformat(),
                end_date=None,
            )
            session.add(team)
            session.flush()
            stats.teams_created += 1
        team_cache[tname] = team

    # 3. Users + memberships — deduplicate by corpus_username
    seen_corpus: set[str] = set()
    for row in intern_rows:
        corpus_username = (row.get("corpus_username") or "").strip()
        if not corpus_username or corpus_username in seen_corpus:
            stats.users_skipped += 1
            continue
        seen_corpus.add(corpus_username)

        existing = session.scalar(select(User).where(User.corpus_username == corpus_username))
        if existing is not None:
            stats.users_skipped += 1
            continue

        doj = _parse_date(row.get("date_of_joining", ""))
        user = User(
            name=row.get("name", "").strip(),
            corpus_username=corpus_username,
            email=None,
            institution_name=row.get("college_name", "").strip() or None,
            gitlab_username=row.get("gitlab_username", "").strip() or None,
            global_username=row.get("global_username", "").strip() or None,
            global_email=row.get("global_email", "").strip() or None,
            date_of_joining=doj,
            role="intern",
            batch_id=batch.id,
        )
        session.add(user)
        session.flush()
        stats.users_created += 1

        tname = row.get("team_name", "").strip()
        team = team_cache.get(tname)
        if team:
            user.team_id = team.id
            membership = TeamMembership(
                user_id=user.id,
                team_id=team.id,
                joined_at=doj,
                left_at=None,
            )
            session.add(membership)

    session.flush()
    return stats
