#!/usr/bin/env python
"""
Standalone seeding script without external volume mounts.
Embeds default team, user, and mentor data inline, but allows CSV overrides via CLI.
Usage (from project root):
    uv run python -m scripts.seed_from_csv_dumps [options]
Options:
    --batch-name NAME          Override batch name (default: ICFAI 2026)
    --batch-start-date DATE    Override batch start date (default: 2026-01-05)
    --teams-csv PATH           CSV file for teams (columns: name,start_date)
    --users-csv PATH           CSV file for users (columns: name,corpus_username,gitlab_username,global_username,global_email,date_of_joining,institution_name,role,team_name)
    --mentors-csv PATH         CSV file for mentor corpus usernames (single column)
    --dry-run                  Print actions without writing to DB
"""

from __future__ import annotations

import argparse
import csv
import sys
from pathlib import Path
from typing import List, Dict

ROOT = Path(__file__).resolve().parents[1]
SRC = ROOT / "src"
for _p in (ROOT, SRC):
    if str(_p) not in sys.path:
        sys.path.insert(0, str(_p))

# ---------- Default inline data (mirrors scripts/seed.py) ----------
DEFAULT_BATCH_NAME = "ICFAI 2026"
DEFAULT_BATCH_START_DATE = "2026-01-05"

DEFAULT_TEAMS = [
    {"name": "Trinity", "start_date": "2026-01-05"},
    {"name": "Magnum", "start_date": "2026-01-05"},
    {"name": "Code Dev", "start_date": "2026-01-05"},
    {"name": "Core", "start_date": "2026-01-05"},
    {"name": "Dev 3", "start_date": "2026-01-05"},
    {"name": "BrainStorm", "start_date": "2026-01-05"},
    {"name": "Mind ops", "start_date": "2026-01-05"},
    {"name": "Sudo", "start_date": "2026-01-05"},
    {"name": "CodeDuo", "start_date": "2026-01-05"},
    {"name": "TrioForce", "start_date": "2026-01-05"},
    {"name": "Techops", "start_date": "2026-01-05"},
    {"name": "TechTitans", "start_date": "2026-01-05"},
    {"name": "VisionPair", "start_date": "2026-01-05"},
    {"name": "Team2Mates", "start_date": "2026-01-05"},
    {"name": "Trishul", "start_date": "2026-01-05"},
]

DEFAULT_USERS = [
    # Sample subset – the full list from seed.py can be copied here if desired.
    {
        "name": "Praneeth Ashish",
        "corpus_username": "praneethashish",
        "gitlab_username": "praneethashish",
        "global_username": "praneethashish",
        "global_email": "praneeth.ashish@gmail.com",
        "date_of_joining": "2026-01-05",
        "institution_name": "ICFAI University",
        "role": "intern",
        "team_name": "Trinity",
    },
    {
        "name": "Lagichetty Kushal",
        "corpus_username": "LagichettyKushal",
        "gitlab_username": "LagichettyKushal",
        "global_username": "LagichettyKushal",
        "global_email": "lagichettykushal@gmail.com",
        "date_of_joining": "2026-01-05",
        "institution_name": "ICFAI University",
        "role": "intern",
        "team_name": "Magnum",
    },
    # Additional users omitted for brevity – the original seed.py contains the full roster.
]

DEFAULT_MENTOR_CORPUS_USERNAMES = ["bhavitha", "saikrishna_b"]

# ---------- Helper functions ----------

def load_csv_dicts(path: Path, required_fields: List[str]) -> List[Dict[str, str]]:
    """Read a CSV file and return a list of dictionaries.
    Rows missing required fields raise a ValueError.
    """
    with path.open(newline="", encoding="utf-8") as f:
        reader = csv.DictReader(f)
        rows = []
        for i, row in enumerate(reader, start=2):
            if not all(field in row for field in required_fields):
                missing = [field for field in required_fields if field not in row]
                raise ValueError(f"CSV {path} missing fields {missing} on line {i}")
            rows.append({k: v.strip() for k, v in row.items()})
        return rows


def load_mentors_csv(path: Path) -> List[str]:
    with path.open(newline="", encoding="utf-8") as f:
        reader = csv.reader(f)
        mentors = []
        for row in reader:
            if row:
                mentors.append(row[0].strip())
        return mentors

# ---------- Argument parsing ----------

def parse_args() -> argparse.Namespace:
    p = argparse.ArgumentParser(description="Standalone seed script with optional CSV overrides.")
    p.add_argument("--batch-name", help="Batch name override")
    p.add_argument("--batch-start-date", help="Batch start date override (YYYY-MM-DD)")
    p.add_argument("--teams-csv", type=Path, help="Path to CSV file defining teams (name,start_date)")
    p.add_argument("--users-csv", type=Path, help="Path to CSV file defining users")
    p.add_argument("--mentors-csv", type=Path, help="Path to CSV file defining mentor corpus usernames")
    p.add_argument("--dry-run", action="store_true", help="Print actions without DB writes")
    return p.parse_args()

# ---------- Main flow ----------

def main() -> int:
    args = parse_args()

    batch_name = args.batch_name or DEFAULT_BATCH_NAME
    batch_start_date = args.batch_start_date or DEFAULT_BATCH_START_DATE

    # Load data – fall back to defaults if CSV not supplied.
    if args.teams_csv:
        teams = load_csv_dicts(args.teams_csv, ["name", "start_date"])
    else:
        teams = DEFAULT_TEAMS

    if args.users_csv:
        users = load_csv_dicts(
            args.users_csv,
            [
                "name",
                "corpus_username",
                "gitlab_username",
                "global_username",
                "global_email",
                "date_of_joining",
                "institution_name",
                "role",
                "team_name",
            ],
        )
    else:
        users = DEFAULT_USERS

    if args.mentors_csv:
        mentor_usernames = load_mentors_csv(args.mentors_csv)
    else:
        mentor_usernames = DEFAULT_MENTOR_CORPUS_USERNAMES

    if args.dry_run:
        print(f"[dry-run] batch: {batch_name} (start: {batch_start_date})")
        print(f"[dry-run] teams ({len(teams)}): {', '.join(t['name'] for t in teams)}")
        print(f"[dry-run] users ({len(users)}):")
        for u in users:
            print(f"  {u.get('corpus_username',''):<30s} | {u.get('role',''):<6s} | team: {u.get('team_name','—')}")
        print(f"[dry-run] mentors: {', '.join(mentor_usernames)}")
        return 0

    from internship_activity_tracker.application.seed_service import seed_all
    from internship_activity_tracker.infrastructure.database import get_session

    with get_session() as session:
        stats = seed_all(
            session,
            batch_name=batch_name,
            batch_start_date=batch_start_date,
            teams=teams,
            users=users,
            mentor_corpus_usernames=mentor_usernames,
        )

    print(f"batch_name         = {batch_name}")
    print(f"batch_created      = {stats.batch_created}")
    print(f"teams_created      = {stats.teams_created}")
    print(f"users_created      = {stats.users_created}")
    print(f"users_skipped      = {stats.users_skipped}")
    print(f"mentor_batches     = {stats.mentor_batches_created}")
    if stats.errors:
        print("errors:")
        for e in stats.errors:
            print(f"  {e}")
    return 0

if __name__ == "__main__":
    raise SystemExit(main())
