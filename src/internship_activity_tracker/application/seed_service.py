from __future__ import annotations

from dataclasses import dataclass, field

from sqlalchemy import select
from sqlalchemy.orm import Session

from internship_activity_tracker.infrastructure.models import Batch, MentorBatch, Team, TeamMembership, User


@dataclass(slots=True)
class SeedStats:
    batch_created: bool = False
    teams_created: int = 0
    users_created: int = 0
    users_skipped: int = 0
    mentor_batches_created: int = 0
    errors: list[str] = field(default_factory=list)


def seed_batch(
    session: Session, *, name: str, start_date: str | None = None, end_date: str | None = None
) -> tuple[Batch, bool]:
    """Upsert a batch by name. Returns (batch, created)."""
    batch = session.scalar(select(Batch).where(Batch.name == name))
    if batch is not None:
        return batch, False
    batch = Batch(name=name, date=start_date, start_date=start_date, end_date=end_date)
    session.add(batch)
    session.flush()
    return batch, True


def seed_teams(session: Session, *, batch: Batch, teams: list[dict]) -> dict[str, Team]:
    """
    Upsert teams for the given batch. Each dict must have 'name' and optionally
    'start_date'. Returns a name→Team mapping for every team in the list.
    """
    team_map: dict[str, Team] = {}
    for row in teams:
        name = row["name"].strip()
        team = session.scalar(select(Team).where(Team.name == name))
        if team is None:
            team = Team(
                name=name,
                batch_id=batch.id,
                start_date=row.get("start_date") or batch.start_date or batch.date,
                end_date=row.get("end_date"),
            )
            session.add(team)
            session.flush()
        team_map[name] = team
    return team_map


def seed_users(
    session: Session,
    *,
    batch: Batch,
    team_map: dict[str, Team],
    users: list[dict],
) -> SeedStats:
    """
    Upsert users (keyed by corpus_username). Each dict must have:
      name, corpus_username, role, date_of_joining, team_name (optional),
      gitlab_username, global_username, global_email, institution_name.

    Creates a TeamMembership row for each user that has a team_name.
    """
    stats = SeedStats()
    for row in users:
        corpus_username = (row.get("corpus_username") or "").strip()
        if not corpus_username:
            stats.users_skipped += 1
            continue

        existing = session.scalar(select(User).where(User.corpus_username == corpus_username))
        if existing is not None:
            stats.users_skipped += 1
            continue

        team_name = (row.get("team_name") or "").strip()
        team = team_map.get(team_name)

        user = User(
            name=(row.get("name") or "").strip(),
            corpus_username=corpus_username,
            email=None,
            institution_name=(row.get("institution_name") or "").strip() or None,
            gitlab_username=(row.get("gitlab_username") or "").strip() or None,
            global_username=(row.get("global_username") or "").strip() or None,
            global_email=(row.get("global_email") or "").strip() or None,
            date_of_joining=row.get("date_of_joining"),
            role=row.get("role") or "intern",
            batch_id=batch.id,
            team_id=team.id if team else None,
        )
        session.add(user)
        session.flush()
        stats.users_created += 1

        if team:
            session.add(
                TeamMembership(
                    user_id=user.id,
                    team_id=team.id,
                    joined_at=row.get("date_of_joining") or batch.start_date,
                    left_at=None,
                )
            )

    session.flush()
    return stats


def seed_mentor_batch(session: Session, *, batch: Batch, mentor_corpus_usernames: list[str]) -> int:
    """
    Assign users as mentors to the given batch (upsert by mentor_id + batch_id).
    Returns the number of new rows created.
    """
    created = 0
    for corpus_username in mentor_corpus_usernames:
        user = session.scalar(select(User).where(User.corpus_username == corpus_username))
        if user is None:
            continue
        existing = session.scalar(
            select(MentorBatch).where(
                MentorBatch.mentor_id == user.id,
                MentorBatch.batch_id == batch.id,
            )
        )
        if existing is not None:
            continue
        session.add(MentorBatch(mentor_id=user.id, batch_id=batch.id))
        created += 1
    session.flush()
    return created


def seed_all(
    session: Session,
    *,
    batch_name: str,
    batch_start_date: str | None,
    teams: list[dict],
    users: list[dict],
    mentor_corpus_usernames: list[str] | None = None,
) -> SeedStats:
    """
    Idempotent top-level seeder. Runs: batch → teams → users → mentor_batches.
    """
    batch, batch_created = seed_batch(session, name=batch_name, start_date=batch_start_date)
    team_map = seed_teams(session, batch=batch, teams=teams)
    stats = seed_users(session, batch=batch, team_map=team_map, users=users)
    stats.batch_created = batch_created
    stats.teams_created = sum(
        1 for t in team_map.values() if session.scalar(select(Team).where(Team.id == t.id)) is not None
    )
    if mentor_corpus_usernames:
        stats.mentor_batches_created = seed_mentor_batch(
            session, batch=batch, mentor_corpus_usernames=mentor_corpus_usernames
        )
    return stats
