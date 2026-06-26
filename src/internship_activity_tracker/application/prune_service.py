from __future__ import annotations

from dataclasses import dataclass

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from internship_activity_tracker.infrastructure.models import Batch, Team, User


@dataclass(slots=True)
class PruneSummary:
    kept_user_id: int
    kept_corpus_username: str
    deleted_users: int
    remaining_users: int
    remaining_teams: int
    remaining_batches: int
    remaining_memberships: int
    kept_team_names: list[str]
    kept_batch_names: list[str]


def prune_to_single_user(session: Session, *, corpus_username: str) -> PruneSummary:
    matches = session.scalars(
        select(User).where(func.lower(User.corpus_username) == corpus_username.strip().lower())
    ).all()
    if not matches:
        raise ValueError(f"User not found for corpus_username={corpus_username!r}")
    if len(matches) > 1:
        raise ValueError(f"Multiple users found for corpus_username={corpus_username!r}")

    keeper = matches[0]

    other_users = session.scalars(select(User).where(User.id != keeper.id)).all()
    deleted_users = len(other_users)
    for user in other_users:
        session.delete(user)
    session.flush()

    keep_team_ids = {membership.team_id for membership in keeper.memberships}
    if keeper.team_id is not None:
        keep_team_ids.add(keeper.team_id)

    all_teams = session.scalars(select(Team)).all()
    for team in all_teams:
        if team.id not in keep_team_ids:
            session.delete(team)
    session.flush()

    keep_batch_ids = {team.batch_id for team in session.scalars(select(Team).where(Team.id.in_(keep_team_ids))).all()}
    if keeper.batch_id is not None:
        keep_batch_ids.add(keeper.batch_id)
    keep_batch_ids.update(assignment.batch_id for assignment in keeper.mentor_batches)

    all_batches = session.scalars(select(Batch)).all()
    for batch in all_batches:
        if batch.id not in keep_batch_ids:
            session.delete(batch)
    session.flush()

    kept_teams = session.scalars(select(Team).order_by(Team.name)).all()
    kept_batches = session.scalars(select(Batch).order_by(Batch.name)).all()

    return PruneSummary(
        kept_user_id=keeper.id,
        kept_corpus_username=keeper.corpus_username,
        deleted_users=deleted_users,
        remaining_users=session.query(User).count(),
        remaining_teams=len(kept_teams),
        remaining_batches=len(kept_batches),
        remaining_memberships=len(keeper.memberships),
        kept_team_names=[team.name for team in kept_teams],
        kept_batch_names=[batch.name for batch in kept_batches],
    )
