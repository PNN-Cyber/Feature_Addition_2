"""
Service for accessing and computing review reciprocity data.

The review reciprocity ratio measures how balanced an intern's code review
activity is. It is stored in the review_reciprocity_stats table and can be
used as a weighted factor in composite grade calculations.

Reciprocity ratio definition
────────────────────────────
    ratio = min(reviews_given, reviews_received) / max(reviews_given, reviews_received)

A ratio of 1.0 means perfect reciprocity (equal reviews given and received).
A ratio of 0.0 means no reviews in one direction.
When both values are 0, the ratio defaults to 0.0.

Composite grade weighting
─────────────────────────
The reciprocity_ratio is incorporated into the composite grade as a
configurable weighted factor. The default weight is 0.15 (15 %), meaning
the reciprocity ratio contributes up to 15 % of the final grade.

    composite_grade = (1 - reciprocity_weight) * base_score
                      + reciprocity_weight * (reciprocity_ratio * max_base_score)

Where:
    - base_score is the existing GitLab activity score (commits, MRs, issues).
    - max_base_score is the maximum possible base score (used for normalization).
    - reciprocity_weight is configurable (default 0.15).
    - reciprocity_ratio is the value from review_reciprocity_stats (0.0 to 1.0).
"""

from __future__ import annotations

from typing import Optional

from sqlalchemy import select
from sqlalchemy.orm import Session

from internship_activity_tracker.infrastructure.models import ReviewReciprocityStat, User

# Default weight for the reciprocity ratio in the composite grade.
# This is configurable and can be overridden by callers.
DEFAULT_RECIPROCITY_WEIGHT: float = 0.15


def get_reciprocity_stat(session: Session, user_id: int) -> Optional[ReviewReciprocityStat]:
    """
    Fetch the latest review reciprocity stat for a given user.

    Returns None if no stat exists for the user.
    """
    return session.scalar(
        select(ReviewReciprocityStat)
        .where(ReviewReciprocityStat.user_id == user_id)
        .order_by(ReviewReciprocityStat.calculated_at.desc())
        .limit(1)
    )


def get_reciprocity_stat_by_gitlab_username(session: Session, gitlab_username: str) -> Optional[ReviewReciprocityStat]:
    """
    Fetch the latest review reciprocity stat for a user by their GitLab username.

    Returns None if the user or stat does not exist.
    """
    user = session.scalar(select(User).where(User.gitlab_username == gitlab_username).limit(1))
    if user is None:
        return None
    return get_reciprocity_stat(session, user.id)


def get_reciprocity_ratio(session: Session, user_id: int) -> float:
    """
    Get the reciprocity ratio for a user.

    Returns 0.0 if no stat exists.
    """
    stat = get_reciprocity_stat(session, user_id)
    return stat.reciprocity_ratio if stat is not None else 0.0


def get_reciprocity_ratio_by_gitlab_username(session: Session, gitlab_username: str) -> float:
    """
    Get the reciprocity ratio for a user by their GitLab username.

    Returns 0.0 if the user or stat does not exist.
    """
    stat = get_reciprocity_stat_by_gitlab_username(session, gitlab_username)
    return stat.reciprocity_ratio if stat is not None else 0.0


def get_reciprocity_stats_for_usernames(session: Session, gitlab_usernames: list[str]) -> dict[str, float]:
    """
    Fetch reciprocity ratios for multiple users by their GitLab usernames.

    Returns a dict mapping gitlab_username -> reciprocity_ratio.
    Users without stats will have a ratio of 0.0.
    """
    if not gitlab_usernames:
        return {}

    users = session.scalars(select(User).where(User.gitlab_username.in_(gitlab_usernames))).all()

    if not users:
        return dict.fromkeys(gitlab_usernames, 0.0)

    user_ids = [u.id for u in users]
    stats = session.scalars(select(ReviewReciprocityStat).where(ReviewReciprocityStat.user_id.in_(user_ids))).all()

    # Build a map of user_id -> latest stat
    stat_map: dict[int, ReviewReciprocityStat] = {}
    for stat in stats:
        existing = stat_map.get(stat.user_id)
        if existing is None or stat.calculated_at > existing.calculated_at:
            stat_map[stat.user_id] = stat

    result: dict[str, float] = {}
    for user in users:
        if user.gitlab_username:
            stat = stat_map.get(user.id)
            result[user.gitlab_username] = stat.reciprocity_ratio if stat else 0.0

    # Ensure all requested usernames are present
    for username in gitlab_usernames:
        if username not in result:
            result[username] = 0.0

    return result


def compute_suggested_grade(
    base_score: int,
    reciprocity_ratio: float,
    *,
    max_base_score: int = 100,
    reciprocity_weight: float = DEFAULT_RECIPROCITY_WEIGHT,
) -> float:
    """
    Compute a composite grade that includes the reciprocity ratio.

    The formula blends the base GitLab activity score with the reciprocity
    ratio using a configurable weight:

        composite = (1 - weight) * base_score + weight * (ratio * max_base_score)

    Parameters
    ----------
    base_score : int
        The existing GitLab activity score (commits, MRs, issues).
    reciprocity_ratio : float
        The review reciprocity ratio (0.0 to 1.0).
    max_base_score : int
        The maximum possible base score used for normalization.
        Defaults to 100.
    reciprocity_weight : float
        The weight given to the reciprocity ratio (0.0 to 1.0).
        Defaults to DEFAULT_RECIPROCITY_WEIGHT (0.15).

    Returns
    -------
    float
        The composite grade as a float.
    """
    # Clamp inputs to valid ranges
    reciprocity_ratio = max(0.0, min(1.0, reciprocity_ratio))
    reciprocity_weight = max(0.0, min(1.0, reciprocity_weight))
    base_score = max(0, base_score)

    base_component = (1.0 - reciprocity_weight) * base_score
    reciprocity_component = reciprocity_weight * (reciprocity_ratio * max_base_score)

    return round(base_component + reciprocity_component, 2)
