"""
Standalone seed script — no external files, no mounts.
Runs inside a Docker container with zero setup.

Usage:
    docker compose exec api uv run python -m scripts.seed_from_csv_dumps
    docker compose exec api uv run python -m scripts.seed_from_csv_dumps --date 2026-06-01
"""

from __future__ import annotations

import argparse
import csv
import sys
from dataclasses import dataclass
from datetime import date
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SRC = ROOT / "src"
for candidate in (ROOT, SRC):
    value = str(candidate)
    if value not in sys.path:
        sys.path.insert(0, value)

from sqlalchemy import select

from internship_activity_tracker.infrastructure.database import get_session
from internship_activity_tracker.infrastructure.models import Batch, Team, TeamMembership, User

DEFAULT_BATCH_NAME = "Sample Batch"

TEAMS_DATA = [
    {"team_id": "dev-3", "team_name": "Dev 3"},
    {"team_id": "trinity", "team_name": "Trinity"},
    {"team_id": "sudo", "team_name": "Sudo"},
    {"team_id": "trishul", "team_name": "Trishul"},
    {"team_id": "brainstorm", "team_name": "BrainStorm"},
    {"team_id": "core", "team_name": "Core"},
    {"team_id": "magnum", "team_name": "Magnum"},
    {"team_id": "trioforce", "team_name": "TrioForce"},
    {"team_id": "techops", "team_name": "Techops"},
    {"team_id": "mind-ops", "team_name": "Mind ops"},
    {"team_id": "codedev", "team_name": "Code-Dev"},
    {"team_id": "visionpair", "team_name": "Vision Pair"},
    {"team_id": "team-2Mates", "team_name": "Team 2Mates"},
    {"team_id": "codeduo", "team_name": "Code Duo"},
    {"team_id": "techtitans", "team_name": "Tech Titans"},
]

INTERNS_DATA = [
    {"intern_id": "lagichettykushal", "intern_name": "Lagichetty Kushal"},
    {"intern_id": "suma2304", "intern_name": "Suma Reddy"},
    {"intern_id": "bhavitha", "intern_name": "Bhavitha"},
    {"intern_id": "prav2702", "intern_name": "Praveena Veeranki"},
    {"intern_id": "vandana_rajuldev", "intern_name": "Vandana Rajuldev"},
    {"intern_id": "bhaskar_battula", "intern_name": "Bhaskar Battula"},
    {"intern_id": "shannu", "intern_name": "Shanmukha Varma"},
    {"intern_id": "sathwikareddy_damanagari", "intern_name": "Sathwikareddy Damanagari"},
    {"intern_id": "mukthanand21", "intern_name": "Mukthananad Reddy"},
    {"intern_id": "saikrishna_b", "intern_name": "Sai Krishna"},
    {"intern_id": "sahasra", "intern_name": "C. Sahasra"},
    {"intern_id": "pranav", "intern_name": "Satya Pranavanadh"},
    {"intern_id": "kgreeshmareddy2004", "intern_name": "K.Greeshma Reddy"},
    {"intern_id": "kumari123", "intern_name": "Prabhukumari"},
    {"intern_id": "laxman_reddy_patlolla", "intern_name": "Laxman Reddy Patlolla"},
    {"intern_id": "praneethashish", "intern_name": "Praneeth Ashish"},
    {"intern_id": "lakshy", "intern_name": "Lakshy Yarlagadda"},
    {"intern_id": "habeebunissa", "intern_name": "Habeebunissa"},
    {"intern_id": "abhilash653", "intern_name": "Abhilash"},
    {"intern_id": "koushik_18", "intern_name": "Koushik"},
    {"intern_id": "vandana1735", "intern_name": "B.Vandana"},
    {"intern_id": "daliboina", "intern_name": "Daliboina Satish"},
    {"intern_id": "sandhyarani_111", "intern_name": "Sandhya Rani"},
    {"intern_id": "kaveri1", "intern_name": "Kaveri"},
    {"intern_id": "rushika_1105", "intern_name": "Rushika"},
    {"intern_id": "aravindswamy", "intern_name": "Aravindswamy"},
    {"intern_id": "jeevana_31", "intern_name": "Jeevana"},
    {"intern_id": "lakshmi_challa_1856", "intern_name": "Lakshmi Challa"},
    {"intern_id": "pavani", "intern_name": "Pavani"},
    {"intern_id": "vai5h", "intern_name": "Vaishnavi Prabhala"},
    {"intern_id": "harshavardhan", "intern_name": "Sai Harshavardhan Madavarapu"},
    {"intern_id": "vaishnavi", "intern_name": "vaishnavi"},
    {"intern_id": "prashanth0812", "intern_name": "Pittla Prashanth"},
    {"intern_id": "ashrithakunjeti", "intern_name": "Ashritha Kunjeti"},
    {"intern_id": "shanmukhapriya", "intern_name": "Vemuri Shanmukha Priya"},
    {"intern_id": "srilatha", "intern_name": "Bandari sri Latha"},
    {"intern_id": "saiteja", "intern_name": "Sai Teja"},
    {"intern_id": "swarna_kanda", "intern_name": "Swarna"},
    {"intern_id": "klaxmi1908", "intern_name": "Kuruva Laxmi"},
    {"intern_id": "pavani_pothuganti_5305", "intern_name": "Pavani Pothuganti"},
]

MEMBERS_DATA = [
    {"team_id": "dev-3", "intern_id": "saikrishna_b", "student_name": "Sai Krishna"},
    {"team_id": "dev-3", "intern_id": "bhavitha", "student_name": "Bhavitha"},
    {"team_id": "dev-3", "intern_id": "harshavardhan", "student_name": "Harsha Vardhan"},
    {"team_id": "trinity", "intern_id": "praneethashish", "student_name": "Praneeth Ashish"},
    {"team_id": "trinity", "intern_id": "vai5h", "student_name": "Vaishnavi Prabhala"},
    {"team_id": "trinity", "intern_id": "kgreeshmareddy2004", "student_name": "Greeshma Kanukunta"},
    {"team_id": "sudo", "intern_id": "vandana1735", "student_name": "Balannagari Vandana Reddy"},
    {"team_id": "sudo", "intern_id": "vandana_rajuldev", "student_name": "Rajuldev Vandana"},
    {"team_id": "sudo", "intern_id": "lakshmi_challa_1856", "student_name": "Challa lakshmi Pavani"},
    {"team_id": "trishul", "intern_id": "mukthanand21", "student_name": "Mukthananad Reddy"},
    {"team_id": "trishul", "intern_id": "shannu", "student_name": "Lanke Shanmukha Varma"},
    {"team_id": "trishul", "intern_id": "rushika_1105", "student_name": "Maddula Rushika Sritha"},
    {"team_id": "brainstorm", "intern_id": "daliboina", "student_name": "Daliboina satish"},
    {"team_id": "brainstorm", "intern_id": "sathwikareddy_damanagari", "student_name": "Damanagari Sathwika"},
    {"team_id": "brainstorm", "intern_id": "sahasra", "student_name": "C.Sahasra"},
    {"team_id": "core", "intern_id": "abhilash653", "student_name": "Abhilash"},
    {"team_id": "core", "intern_id": "swarna_kanda", "student_name": "kanda swarna rathna madhuri"},
    {"team_id": "core", "intern_id": "laxman_reddy_patlolla", "student_name": "Laxman Reddy"},
    {"team_id": "magnum", "intern_id": "lagichettykushal", "student_name": "Lagichetty Kushal"},
    {"team_id": "magnum", "intern_id": "lakshy", "student_name": "Lakshy Yarlagadda"},
    {"team_id": "magnum", "intern_id": "pavani", "student_name": "Nagi Reddy Pavani"},
    {"team_id": "trioforce", "intern_id": "aravindswamy", "student_name": "Aravindswamy"},
    {"team_id": "trioforce", "intern_id": "suma2304", "student_name": "Suma Reddy"},
    {"team_id": "trioforce", "intern_id": "koushik_18", "student_name": "Koushik Reddy"},
    {"team_id": "techops", "intern_id": "kumari123", "student_name": "Prabhu kumari"},
    {"team_id": "techops", "intern_id": "habeebunissa", "student_name": "Habiba"},
    {"team_id": "techops", "intern_id": "jeevana_31", "student_name": "Chesetti Sai Jeevana Jyothi"},
    {"team_id": "mind-ops", "intern_id": "bhaskar_battula", "student_name": "Bhaskar"},
    {"team_id": "mind-ops", "intern_id": "saiteja", "student_name": "Sai Teja"},
    {"team_id": "mind-ops", "intern_id": "pranav", "student_name": "Satya Pranavanadh"},
    {"team_id": "codedev", "intern_id": "srilatha", "student_name": "Bandari Sri Latha"},
    {"team_id": "codedev", "intern_id": "klaxmi1908", "student_name": "Kuruva Laxmi"},
    {"team_id": "visionpair", "intern_id": "ashrithakunjeti", "student_name": "Ashritha Kunjeti"},
    {"team_id": "visionpair", "intern_id": "sandhyarani_111", "student_name": "Sandhya"},
    {"team_id": "team-2Mates", "intern_id": "prav2702", "student_name": "Praveena Veeranki"},
    {"team_id": "team-2Mates", "intern_id": "shanmukhapriya", "student_name": "Vemuri Shanmukha Priya"},
    {"team_id": "codeduo", "intern_id": "vaishnavi", "student_name": "vaishnavi"},
    {"team_id": "codeduo", "intern_id": "pavani_pothuganti_5305", "student_name": "Pavani Pothuganti"},
    {"team_id": "techtitans", "intern_id": "prashanth0812", "student_name": "Pittla Prashanth"},
    {"team_id": "techtitans", "intern_id": "kaveri1", "student_name": "Mamidi Kaveri"},
]


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Seed database from CSV dumps.")
    parser.add_argument(
        "--teams",
        default=None,
        help="Path to teams.csv (optional — embedded data used by default)",
    )
    parser.add_argument(
        "--interns",
        default=None,
        help="Path to interns.csv (optional — embedded data used by default)",
    )
    parser.add_argument(
        "--members",
        default=None,
        help="Path to team_members.csv (optional — embedded data used by default)",
    )
    parser.add_argument(
        "--date",
        default=None,
        help="ISO date (YYYY-MM-DD) for joined_at/start_date. Defaults to today.",
    )
    parser.add_argument(
        "--batch-name",
        default=DEFAULT_BATCH_NAME,
        help=f"Batch name to create or reuse (default: '{DEFAULT_BATCH_NAME}')",
    )
    return parser.parse_args()


def _load_csv(path: str | None, fallback: list[dict[str, str]]) -> list[dict[str, str]]:
    if path is None:
        return fallback
    p = Path(path)
    if not p.exists():
        print(f"ERROR: {p} not found")
        sys.exit(1)
    with open(p, newline="") as f:
        return list(csv.DictReader(f))


@dataclass(slots=True)
class SeedStats:
    batch_created: bool = False
    teams_created: int = 0
    teams_skipped: int = 0
    users_created: int = 0
    users_skipped: int = 0
    memberships_created: int = 0


def main() -> int:
    args = parse_args()
    seed_date = args.date or date.today().isoformat()
    batch_name = args.batch_name

    # ── Load data (from file if --teams/--interns/--members given, else embedded) ──
    teams_raw = _load_csv(args.teams, TEAMS_DATA)
    interns_raw = _load_csv(args.interns, INTERNS_DATA)
    members_raw = _load_csv(args.members, MEMBERS_DATA)

    team_name_map: dict[str, str] = {
        row["team_id"].strip(): row["team_name"].strip() for row in teams_raw
    }

    intern_name_map: dict[str, str] = {
        row["intern_id"].strip(): row["intern_name"].strip() for row in interns_raw
    }

    student_name_map: dict[str, str] = {
        row["intern_id"].strip(): row["student_name"].strip() for row in members_raw
    }

    all_intern_ids: set[str] = set(intern_name_map.keys()) | set(student_name_map.keys())

    member_rows: list[dict[str, str]] = [
        {"team_id": row["team_id"].strip(), "intern_id": row["intern_id"].strip()}
        for row in members_raw
    ]

    stats = SeedStats()

    with get_session() as session:
        # ── Batch ──
        batch = session.scalar(select(Batch).where(Batch.name == batch_name))
        if batch is None:
            batch = Batch(
                name=batch_name,
                date=date.today().isoformat(),
                start_date=seed_date,
                end_date=None,
            )
            session.add(batch)
            session.flush()
            stats.batch_created = True
            print(f"Created batch: {batch_name}")
        else:
            print(f"Reusing existing batch: {batch_name}")

        # ── Teams ──
        team_cache: dict[str, Team] = {}
        for csv_team_id, team_name in team_name_map.items():
            existing = session.scalar(select(Team).where(Team.name == team_name))
            if existing is not None:
                team_cache[csv_team_id] = existing
                stats.teams_skipped += 1
                continue

            team = Team(
                name=team_name,
                batch_id=batch.id,
                start_date=seed_date,
                end_date=None,
            )
            session.add(team)
            session.flush()
            team_cache[csv_team_id] = team
            stats.teams_created += 1

        # ── Users (interns) ──
        user_cache: dict[str, User] = {}
        for intern_id in sorted(all_intern_ids):
            existing = session.scalar(
                select(User).where(User.corpus_username == intern_id)
            )
            if existing is not None:
                user_cache[intern_id] = existing
                stats.users_skipped += 1
                continue

            name = (
                student_name_map.get(intern_id)
                or intern_name_map.get(intern_id)
                or intern_id
            )

            user = User(
                name=name,
                corpus_username=intern_id,
                role="intern",
                batch_id=batch.id,
                date_of_joining=seed_date,
            )
            session.add(user)
            session.flush()
            user_cache[intern_id] = user
            stats.users_created += 1

        # ── Team Memberships ──
        for mr in member_rows:
            team = team_cache.get(mr["team_id"])
            user = user_cache.get(mr["intern_id"])
            if team is None or user is None:
                continue

            existing_membership = session.scalar(
                select(TeamMembership).where(
                    TeamMembership.user_id == user.id,
                    TeamMembership.team_id == team.id,
                    TeamMembership.left_at.is_(None),
                )
            )
            if existing_membership is not None:
                continue

            user.team_id = team.id
            membership = TeamMembership(
                user_id=user.id,
                team_id=team.id,
                joined_at=seed_date,
                left_at=None,
            )
            session.add(membership)
            stats.memberships_created += 1

    # ── Summary ──
    print()
    print(f"Batch:           {batch_name}")
    print(f"Seed date:       {seed_date}")
    print(f"Batch created:   {stats.batch_created}")
    print(f"Teams created:   {stats.teams_created}")
    print(f"Teams skipped:   {stats.teams_skipped}")
    print(f"Users created:   {stats.users_created}")
    print(f"Users skipped:   {stats.users_skipped}")
    print(f"Memberships:     {stats.memberships_created}")

    return 0


if __name__ == "__main__":
    raise SystemExit(main())
