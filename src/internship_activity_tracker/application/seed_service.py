from __future__ import annotations

from dataclasses import dataclass
from datetime import date, timedelta

from sqlalchemy import select
from sqlalchemy.orm import Session

from internship_activity_tracker.infrastructure.models import Batch, Team, TeamMembership, User

DEFAULT_BATCH_NAME = "Local Test Batch"


@dataclass(slots=True)
class SeedStats:
    batch_created: bool = False
    users_created: int = 0
    teams_created: int = 0
    memberships_created: int = 0
    mentor_assignments: int = 0


def seed_frontend_csvs(
    session: Session,
    *,
    batch_name: str = DEFAULT_BATCH_NAME,
) -> SeedStats:
    stats = SeedStats()
    batch = session.scalar(select(Batch).where(Batch.name == batch_name))
    if batch is None:
        batch = Batch(
            name=batch_name,
            date=date.today().isoformat(),
            start_date=None,
            end_date=None,
        )
        session.add(batch)
        session.flush()
        stats.batch_created = True
    return stats


def seed_demo_data(session: Session, batch_name: str = "Demo Batch 2024") -> SeedStats:
    """
    Populates the database with a realistic and 'complete' hierarchy of demo data.
    Supports multiple batches by making team/intern names batch-specific.
    """
    from internship_activity_tracker.infrastructure.models import MentorBatch, Team, TeamMembership, User

    stats = SeedStats()
    today_dt = date.today()
    today = today_dt.isoformat()
    last_month = (today_dt - timedelta(days=30)).isoformat()
    
    # Identifier for batch-specific users/teams
    suffix = batch_name.lower().replace(" ", "_")

    # 1. Create Demo Batch
    batch = session.scalar(select(Batch).where(Batch.name == batch_name))
    if not batch:
        batch = Batch(name=batch_name, date=last_month, start_date=last_month)
        session.add(batch)
        session.flush()
        stats.batch_created = True

    # 2. Create Users
    user_data = [
        # Global Users (Admins/Mentors are shared)
        {"name": "Super Admin", "corpus_username": "admin", "role": "admin", "email": "admin@example.com"},
        {"name": "Lead Mentor", "corpus_username": "mentor", "role": "mentor", "email": "mentor@example.com"},
        # Batch-Specific Interns
        {
            "name": f"Intern Alpha ({batch_name})",
            "corpus_username": f"intern1_{suffix}",
            "role": "intern",
            "gitlab_username": f"alpha_{suffix}",
            "email": f"alpha_{suffix}@example.com",
            "date_of_joining": last_month,
        },
        {
            "name": f"Intern Beta ({batch_name})",
            "corpus_username": f"intern2_{suffix}",
            "role": "intern",
            "gitlab_username": f"beta_{suffix}",
            "email": f"beta_{suffix}@example.com",
            "date_of_joining": last_month,
        },
        {
            "name": f"Intern Gamma ({batch_name})",
            "corpus_username": f"intern3_{suffix}",
            "role": "intern",
            "gitlab_username": f"gamma_{suffix}",
            "email": f"gamma_{suffix}@example.com",
            "date_of_joining": last_month,
        },
    ]

    users: dict[str, User] = {}
    for data in user_data:
        u = session.scalar(select(User).where(User.corpus_username == data["corpus_username"]))
        if not u:
            u = User(
                name=data["name"],
                corpus_username=data["corpus_username"],
                role=data["role"],
                email=data.get("email"),
                batch_id=batch.id if data["role"] == "intern" else None,
                gitlab_username=data.get("gitlab_username"),
                date_of_joining=data.get("date_of_joining"),
            )
            session.add(u)
            stats.users_created += 1
        users[data["corpus_username"]] = u
    session.flush()

    # 3. Mentor Assignment
    mentor = users["mentor"]
    assignment = session.scalar(
        select(MentorBatch).where(MentorBatch.mentor_id == mentor.id, MentorBatch.batch_id == batch.id)
    )
    if not assignment:
        session.add(MentorBatch(mentor_id=mentor.id, batch_id=batch.id))
        stats.mentor_assignments += 1

    # 4. Create Teams (Batch-Specific names to satisfy global uniqueness)
    team_bases = ["Frontend Team", "Backend Team", "DevOps Team"]
    teams: dict[str, Team] = {}
    for base in team_bases:
        full_name = f"{base} ({batch_name})"
        t = session.scalar(select(Team).where(Team.name == full_name))
        if not t:
            t = Team(name=full_name, batch_id=batch.id, start_date=last_month)
            session.add(t)
            stats.teams_created += 1
        teams[base] = t
    session.flush()

    # 5. Assign Interns and Simulate Movement
    # intern1: Frontend -> Backend
    u1 = users[f"intern1_{suffix}"]
    t_front = teams["Frontend Team"]
    t_back = teams["Backend Team"]
    
    if not session.scalar(select(TeamMembership).where(TeamMembership.user_id == u1.id)):
        session.add(TeamMembership(user_id=u1.id, team_id=t_front.id, joined_at=last_month, left_at=today))
        u1.team_id = t_back.id
        session.add(TeamMembership(user_id=u1.id, team_id=t_back.id, joined_at=today))
        stats.memberships_created += 2
    
    # intern2: Backend
    u2 = users[f"intern2_{suffix}"]
    if u2.team_id != t_back.id:
        u2.team_id = t_back.id
        session.add(TeamMembership(user_id=u2.id, team_id=t_back.id, joined_at=last_month))
        stats.memberships_created += 1

    # intern3: Frontend
    u3 = users[f"intern3_{suffix}"]
    if u3.team_id != t_front.id:
        u3.team_id = t_front.id
        session.add(TeamMembership(user_id=u3.id, team_id=t_front.id, joined_at=last_month))
        stats.memberships_created += 1

    session.flush()
    return stats
