from __future__ import annotations

from sqlalchemy.orm import Session

from internship_activity_tracker.application.access import can_access_batch
from internship_activity_tracker.application.exceptions import ForbiddenError, NotFoundError
from internship_activity_tracker.infrastructure.models import User


def _count_hackathon_participations(session: Session, user_id: int) -> int:
    # ponytail: hackathons (#29-#32) aren't implemented in this codebase yet —
    # always 0 until that table/service exists. Swap for a real query then.
    return 0


def _distinct_activity_point_keys(session: Session, user_id: int) -> list[str]:
    # ponytail: the Activity Point Programme (#61's activity_point_entries)
    # doesn't exist yet — always empty until that table exists.
    return []


def get_org_activity_breadth(session: Session, actor: User, user_id: int | None = None) -> dict:
    """distinct_org_activities_participated — hackathon submissions + distinct
    Activity Point Programme activity_key entries (issue #109).

    Pure aggregation over #29-#32 (hackathons) and #61 (Activity Point
    Programme) — both currently unbuilt, so this returns zero/empty until
    they land. The aggregation shape and endpoint are ready for real data.
    """
    target_id = actor.id if user_id is None else user_id
    if target_id != actor.id:
        target = session.get(User, target_id)
        if target is None:
            raise NotFoundError(f"User {target_id} not found.")
        if actor.role == "admin":
            pass
        elif (
            actor.role == "mentor" and target.batch_id is not None and can_access_batch(session, actor, target.batch_id)
        ):
            pass
        else:
            raise ForbiddenError("You do not have access to this user's breadth metrics.")

    hackathon_count = _count_hackathon_participations(session, target_id)
    activity_keys = _distinct_activity_point_keys(session, target_id)

    return {
        "user_id": target_id,
        "hackathon_participations": hackathon_count,
        "distinct_activity_keys": activity_keys,
        "distinct_org_activities_participated": hackathon_count + len(activity_keys),
    }
