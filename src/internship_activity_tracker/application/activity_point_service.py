from __future__ import annotations

from datetime import datetime

from sqlalchemy import func, select
from sqlalchemy.orm import Session, selectinload

from internship_activity_tracker.application.access import can_access_batch, require_role
from internship_activity_tracker.application.exceptions import AppError, ForbiddenError, NotFoundError
from internship_activity_tracker.infrastructure.models import (
    ActivityAttributeTag,
    ActivityPointEntry,
    NBAGraduateAttribute,
    User,
)

ACTIVITY_KEYS = [
    "Prepare/implement plan to create local job opportunities",
    "Prepare/implement plan to improve education quality in a village",
    "Prepare an actionable DPR for doubling village income",
    "Develop a sustainable water management system",
    "Prepare/improve a plan to improve village health parameters",
    "Develop/implement low-cost sanitation facilities",
    "Prepare/implement plan to promote local tourism",
    "Implement/develop technology solutions to improve quality of life",
    "Prepare/implement a solution for energy conservation",
    "Prepare/implement plan to skill village youth and provide employment",
    "Develop localized techniques for construction-cost reduction",
    "Prepare/implement plan for sustainable village growth",
    "Set up an information-imparting club for women (social/economic issues)",
    "Develop/manage an efficient garbage-disposal system",
    "Contribute to a national-level government initiative (Digital India/Skill India/Swachh Bharat, etc.)",
]
NBA_ATTRIBUTE_SEED_DATA = [
    {
        "code": "GA1",
        "name": "Engineering Knowledge",
        "description": "Apply engineering fundamentals, mathematics, and science to solve practical problems.",
    },
    {
        "code": "GA2",
        "name": "Problem Analysis",
        "description": "Identify, formulate, and analyze complex engineering problems using appropriate tools and techniques.",
    },
    {
        "code": "GA3",
        "name": "Design and Development",
        "description": "Design solutions, systems, and components to meet specified requirements under realistic constraints.",
    },
    {
        "code": "GA4",
        "name": "Investigation of Complex Problems",
        "description": "Investigate complex problems using research, experimentation, and data analysis methods.",
    },
    {
        "code": "GA5",
        "name": "Modern Tool Usage",
        "description": "Use current engineering tools, software, and technologies effectively and responsibly.",
    },
    {
        "code": "GA6",
        "name": "Engineer and Society",
        "description": "Understand the impact of engineering solutions on society, culture, and public welfare.",
    },
    {
        "code": "GA7",
        "name": "Environment and Sustainability",
        "description": "Apply environmental and sustainability principles to engineering practice.",
    },
    {
        "code": "GA8",
        "name": "Ethics",
        "description": "Demonstrate professional ethics, integrity, and accountability in engineering decisions.",
    },
    {
        "code": "GA9",
        "name": "Individual and Team Work",
        "description": "Work effectively as an individual and in multidisciplinary teams to accomplish common goals.",
    },
    {
        "code": "GA10",
        "name": "Communication",
        "description": "Communicate engineering ideas clearly and effectively through oral, written, and visual means.",
    },
    {
        "code": "GA11",
        "name": "Project Management",
        "description": "Plan, manage, and execute projects using appropriate management methods and tools.",
    },
    {
        "code": "GA12",
        "name": "Life-long Learning",
        "description": "Demonstrate the ability to engage in ongoing learning and adapt to changing technical and professional environments.",
    },
]
VALID_STATUSES = {"draft", "submitted", "evaluated"}
MAX_POINTS = 20
MIN_POINTS = 0


def _assert_activity_key(activity_key: str) -> None:
    if activity_key not in ACTIVITY_KEYS:
        raise AppError("Invalid activity key.")


def _assert_status(status: str) -> None:
    if status not in VALID_STATUSES:
        raise AppError("Invalid entry status.")


def _assert_points(points_awarded: int | None) -> None:
    if points_awarded is None:
        return
    if points_awarded < MIN_POINTS or points_awarded > MAX_POINTS:
        raise AppError(f"Points awarded must be between {MIN_POINTS} and {MAX_POINTS}.")


def _ensure_nba_attributes_seeded(session: Session) -> None:
    existing_codes = set(session.scalars(select(NBAGraduateAttribute.code)).all())
    missing_attributes = [
        NBAGraduateAttribute(**attribute_data)
        for attribute_data in NBA_ATTRIBUTE_SEED_DATA
        if attribute_data["code"] not in existing_codes
    ]
    if missing_attributes:
        session.add_all(missing_attributes)
        session.flush()


def _get_entry(session: Session, entry_id: int) -> ActivityPointEntry:
    entry = session.scalar(
        select(ActivityPointEntry)
        .options(
            selectinload(ActivityPointEntry.user),
            selectinload(ActivityPointEntry.attribute_tags).selectinload(ActivityAttributeTag.attribute),
        )
        .where(ActivityPointEntry.id == entry_id)
    )
    if entry is None:
        raise NotFoundError("Activity point entry not found.")
    return entry


def _entry_to_dict(entry: ActivityPointEntry) -> dict:
    return {
        "id": entry.id,
        "user_id": entry.user_id,
        "activity_key": entry.activity_key,
        "duration_hours": float(entry.duration_hours) if entry.duration_hours is not None else None,
        "evidence_description": entry.evidence_description or "",
        "status": entry.status,
        "points_awarded": entry.points_awarded,
        "evaluated_by": entry.evaluated_by,
        "evaluated_at": entry.evaluated_at.isoformat() if entry.evaluated_at else None,
        "created_at": entry.created_at.isoformat(),
        "updated_at": entry.updated_at.isoformat(),
        "attribute_ids": [tag.attribute_id for tag in entry.attribute_tags],
    }


def create_activity_point_entry(session: Session, actor: User, payload: dict) -> dict:
    require_role(actor, "intern")
    activity_key = str(payload.get("activity_key") or "").strip()
    _assert_activity_key(activity_key)
    duration = payload.get("duration_hours")
    if duration is not None and duration < 0:
        raise AppError("Duration hours cannot be negative.")

    entry = ActivityPointEntry(
        user_id=actor.id,
        activity_key=activity_key,
        duration_hours=duration,
        evidence_description=(str(payload.get("evidence_description") or "").strip() or None),
        status="draft",
    )
    session.add(entry)
    session.flush()
    return _entry_to_dict(entry)


def list_my_activity_point_entries(session: Session, actor: User) -> list[dict]:
    entries = session.scalars(
        select(ActivityPointEntry)
        .options(selectinload(ActivityPointEntry.attribute_tags))
        .where(ActivityPointEntry.user_id == actor.id)
        .order_by(ActivityPointEntry.created_at.desc())
    ).all()
    return [_entry_to_dict(entry) for entry in entries]


def _assert_access_to_entry(session: Session, actor: User, entry: ActivityPointEntry) -> None:
    if actor.role == "admin":
        return
    if actor.role == "mentor":
        batch_id = entry.user.batch_id
        if batch_id is None or not can_access_batch(session, actor, batch_id):
            raise ForbiddenError("You do not have access to this activity entry.")
        return
    if actor.role == "intern" and actor.id == entry.user_id:
        return
    raise ForbiddenError("You do not have permission to access this activity entry.")


def evaluate_activity_point_entry(session: Session, actor: User, entry_id: int, payload: dict) -> dict:
    require_role(actor, "mentor", "admin")
    entry = _get_entry(session, entry_id)
    _assert_access_to_entry(session, actor, entry)

    status = str(payload.get("status") or entry.status).strip()
    points_awarded = payload.get("points_awarded")
    if points_awarded is not None:
        _assert_points(points_awarded)

    _assert_status(status)
    if status == "evaluated" and points_awarded is None:
        raise AppError("Evaluated entries must include awarded points.")

    entry.status = status
    entry.points_awarded = points_awarded
    entry.evaluated_by = actor.id
    entry.evaluated_at = datetime.utcnow()
    session.flush()
    return _entry_to_dict(entry)


def assign_nba_attributes(session: Session, actor: User, entry_id: int, attribute_ids: list[int]) -> dict:
    _ensure_nba_attributes_seeded(session)
    entry = _get_entry(session, entry_id)
    _assert_access_to_entry(session, actor, entry)

    unique_ids = list(dict.fromkeys(attribute_ids))
    if unique_ids:
        attributes = session.scalars(select(NBAGraduateAttribute).where(NBAGraduateAttribute.id.in_(unique_ids))).all()
        if len(attributes) != len(unique_ids):
            raise NotFoundError("One or more NBA graduate attributes were not found.")
        entry.attribute_tags = [ActivityAttributeTag(attribute_id=attribute_id) for attribute_id in unique_ids]
    else:
        entry.attribute_tags = []
    session.flush()
    return _entry_to_dict(entry)


def get_nba_attributes(session: Session) -> list[dict]:
    _ensure_nba_attributes_seeded(session)
    attributes = session.scalars(select(NBAGraduateAttribute).order_by(NBAGraduateAttribute.code)).all()
    return [
        {
            "id": attribute.id,
            "code": attribute.code,
            "name": attribute.name,
            "description": attribute.description or "",
        }
        for attribute in attributes
    ]


def get_activity_coverage_for_user(session: Session, actor: User, user_id: int) -> dict:
    target_user = session.get(User, user_id)
    if target_user is None:
        raise NotFoundError("User not found.")
    if actor.role == "mentor":
        batch_id = target_user.batch_id
        if batch_id is None or not can_access_batch(session, actor, batch_id):
            raise ForbiddenError("You do not have access to this user report.")
    if actor.role == "intern" and actor.id != user_id:
        raise ForbiddenError("You do not have permission to view this report.")

    coverage_rows = session.execute(
        select(
            NBAGraduateAttribute.id,
            NBAGraduateAttribute.code,
            NBAGraduateAttribute.name,
            NBAGraduateAttribute.description,
            func.count(ActivityAttributeTag.id).label("usage_count"),
        )
        .join(ActivityAttributeTag)
        .join(ActivityPointEntry)
        .where(ActivityPointEntry.user_id == user_id)
        .group_by(
            NBAGraduateAttribute.id,
            NBAGraduateAttribute.code,
            NBAGraduateAttribute.name,
            NBAGraduateAttribute.description,
        )
    ).all()

    total_points = session.scalar(
        select(func.coalesce(func.sum(ActivityPointEntry.points_awarded), 0)).where(
            ActivityPointEntry.user_id == user_id
        )
    )
    total_entries = session.scalar(
        select(func.count(ActivityPointEntry.id)).where(ActivityPointEntry.user_id == user_id)
    )

    return {
        "user_id": user_id,
        "total_entries": int(total_entries or 0),
        "total_points_awarded": int(total_points or 0),
        "coverage": [
            {
                "attribute_id": row.id,
                "code": row.code,
                "name": row.name,
                "description": row.description or "",
                "usage_count": int(row.usage_count),
            }
            for row in coverage_rows
        ],
    }


def get_activity_coverage_for_batch(session: Session, actor: User, batch_id: int) -> dict:
    if actor.role == "mentor" and not can_access_batch(session, actor, batch_id):
        raise ForbiddenError("You do not have access to this batch report.")
    if actor.role == "intern":
        raise ForbiddenError("Only mentors and admins can view batch reports.")

    coverage_rows = session.execute(
        select(
            NBAGraduateAttribute.id,
            NBAGraduateAttribute.code,
            NBAGraduateAttribute.name,
            NBAGraduateAttribute.description,
            func.count(ActivityAttributeTag.id).label("usage_count"),
        )
        .join(ActivityAttributeTag)
        .join(ActivityPointEntry)
        .join(User, ActivityPointEntry.user_id == User.id)
        .where(User.batch_id == batch_id)
        .group_by(
            NBAGraduateAttribute.id,
            NBAGraduateAttribute.code,
            NBAGraduateAttribute.name,
            NBAGraduateAttribute.description,
        )
    ).all()

    total_points = session.scalar(
        select(func.coalesce(func.sum(ActivityPointEntry.points_awarded), 0))
        .join(User, ActivityPointEntry.user_id == User.id)
        .where(User.batch_id == batch_id)
    )
    total_entries = session.scalar(
        select(func.count(ActivityPointEntry.id))
        .join(User, ActivityPointEntry.user_id == User.id)
        .where(User.batch_id == batch_id)
    )

    return {
        "total_entries": int(total_entries or 0),
        "total_points_awarded": int(total_points or 0),
        "coverage": [
            {
                "attribute_id": row.id,
                "code": row.code,
                "name": row.name,
                "description": row.description or "",
                "usage_count": int(row.usage_count),
            }
            for row in coverage_rows
        ],
    }
