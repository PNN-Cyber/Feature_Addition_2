"""
Seed the PostgreSQL database with the ICFAI 2026 intern roster.

Usage (from the project root):
    python scripts/seed.py
    python scripts/seed.py --dry-run     # print what would be seeded, no DB writes
"""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SRC = ROOT / "src"
for _p in (ROOT, SRC):
    if str(_p) not in sys.path:
        sys.path.insert(0, str(_p))

# ── ICFAI 2026 batch config ───────────────────────────────────────────────────

BATCH_NAME = "ICFAI 2026"
BATCH_START_DATE = "2026-01-05"

# ── Teams ─────────────────────────────────────────────────────────────────────

TEAMS = [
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

# ── Interns & mentors ─────────────────────────────────────────────────────────

USERS = [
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
    {
        "name": "Bandari Sri Latha",
        "corpus_username": "srilatha",
        "gitlab_username": "srilathabandari",
        "global_username": "srilathabandari",
        "global_email": "srilathabandari18@gmail.com",
        "date_of_joining": "2026-02-20",
        "institution_name": "ICFAI University",
        "role": "intern",
        "team_name": "Code Dev",
    },
    {
        "name": "Mondyagu Abhilash",
        "corpus_username": "abhilash653",
        "gitlab_username": "Abhilash653",
        "global_username": "mondyaguabhilash",
        "global_email": "mondyaguabhilash@gmail.com",
        "date_of_joining": "2026-01-05",
        "institution_name": "ICFAI University",
        "role": "intern",
        "team_name": "Core",
    },
    {
        "name": "Patlolla Laxman Reddy",
        "corpus_username": "laxman_reddy_patlolla",
        "gitlab_username": "laxmanreddyptlolla",
        "global_username": "Lakshman Reddy Patlolla",
        "global_email": "patlollalakshmanreddy15@gmail.com",
        "date_of_joining": "2026-01-05",
        "institution_name": "ICFAI University",
        "role": "intern",
        "team_name": "Core",
    },
    {
        "name": "Lakshy Yarlagadda",
        "corpus_username": "lakshy",
        "gitlab_username": "Lakshy",
        "global_username": "Lakshy",
        "global_email": "lakshyyarlagadda1@gmail.com",
        "date_of_joining": "2026-01-05",
        "institution_name": "ICFAI University",
        "role": "intern",
        "team_name": "Magnum",
    },
    {
        "name": "k greeshma reddy",
        "corpus_username": "kgreeshmareddy2004",
        "gitlab_username": "kanukuntagreeshma2004",
        "global_username": "kanukuntagreeshma2004",
        "global_email": "kanukuntagreeshma2004@gmail.com",
        "date_of_joining": "2026-05-01",
        "institution_name": "ICFAI University",
        "role": "intern",
        "team_name": "Trinity",
    },
    {
        "name": "Mohana Sri Bhavitha",
        "corpus_username": "bhavitha",
        "gitlab_username": "MohanaSriBhavitha",
        "global_username": "Bhavitha_gitlab",
        "global_email": "mohanasribhavitha@gmail.com",
        "date_of_joining": "2026-01-05",
        "institution_name": "ICFAI University",
        "role": "admin",
        "team_name": "Dev 3",
    },
    {
        "name": "Sathwika",
        "corpus_username": "sathwikareddy_damanagari",
        "gitlab_username": "Sathwikareddy_Damanagari",
        "global_username": "Sathwikareddy_Damanagari",
        "global_email": "sathvikar48@gmail.com",
        "date_of_joining": "2026-01-05",
        "institution_name": "ICFAI University",
        "role": "intern",
        "team_name": "BrainStorm",
    },
    {
        "name": "R Satya Pranav",
        "corpus_username": "pranav",
        "gitlab_username": "Pranav_rs",
        "global_username": "Pranav_rs",
        "global_email": "pranavrayapureddy04@gmail.com",
        "date_of_joining": "2026-01-05",
        "institution_name": "ICFAI University",
        "role": "intern",
        "team_name": "Mind ops",
    },
    {
        "name": "R Vandana",
        "corpus_username": "vandana_rajuldev",
        "gitlab_username": "vandana_rajuldev",
        "global_username": "vandana_rajuldev",
        "global_email": "vandanarajuldev@gmail.com",
        "date_of_joining": "2026-01-05",
        "institution_name": "ICFAI University",
        "role": "intern",
        "team_name": "Sudo",
    },
    {
        "name": "Sahasra",
        "corpus_username": "sahasra",
        "gitlab_username": "Sahasraa",
        "global_username": "Sahasraa",
        "global_email": "sahasrareddy0009@gmail.com",
        "date_of_joining": "2026-01-05",
        "institution_name": "ICFAI University",
        "role": "intern",
        "team_name": "BrainStorm",
    },
    {
        "name": "Bhaskar Battula",
        "corpus_username": "bhaskar_battula",
        "gitlab_username": "Bhaskar_Battula",
        "global_username": "battulabhaskar543",
        "global_email": "battulabhaskar543@gmail.com",
        "date_of_joining": "2026-01-05",
        "institution_name": "ICFAI University",
        "role": "intern",
        "team_name": "Mind ops",
    },
    {
        "name": "Bikkumalla sai krishna",
        "corpus_username": "saikrishna_b",
        "gitlab_username": "Saikrishna_b",
        "global_username": "Saikrishna_b",
        "global_email": "saikrishnabikkumala@gmail.com",
        "date_of_joining": "2026-01-05",
        "institution_name": "ICFAI University",
        "role": "intern",
        "team_name": "Dev 3",
    },
    {
        "name": "D.Vaishnavi",
        "corpus_username": "vaishnavi",
        "gitlab_username": "dasarajulavaishnavi04",
        "global_username": "Vaishnavi",
        "global_email": "dasarajulavaishnavi04@gmail.com",
        "date_of_joining": "2026-02-20",
        "institution_name": "ICFAI University",
        "role": "intern",
        "team_name": "CodeDuo",
    },
    {
        "name": "suma",
        "corpus_username": "Suma2304",
        "gitlab_username": "Suma2304",
        "global_username": "Suma2304",
        "global_email": "psumareddy230405@gmail.com",
        "date_of_joining": "2026-01-05",
        "institution_name": "ICFAI University",
        "role": "intern",
        "team_name": "TrioForce",
    },
    {
        "name": "prabhu kumari",
        "corpus_username": "kumari123",
        "gitlab_username": "kumari123",
        "global_username": "kumari123",
        "global_email": "kumari612005@gmail.com",
        "date_of_joining": "2026-01-05",
        "institution_name": "ICFAI University",
        "role": "intern",
        "team_name": "Techops",
    },
    {
        "name": "Prashanth",
        "corpus_username": "prashanth0812",
        "gitlab_username": "prashanth0812",
        "global_username": "prashanth0812",
        "global_email": "prashanthpittla0812@gmail.com",
        "date_of_joining": "2026-02-20",
        "institution_name": "ICFAI University",
        "role": "intern",
        "team_name": "TechTitans",
    },
    {
        "name": "ashrithakunjeti",
        "corpus_username": "ashrithakunjeti",
        "gitlab_username": "ashrithakunjeti",
        "global_username": "ashrithakunjeti",
        "global_email": "ashrithakunjeti@gmail.com",
        "date_of_joining": "2026-02-20",
        "institution_name": "ICFAI University",
        "role": "intern",
        "team_name": "VisionPair",
    },
    {
        "name": "Veeranki Praveena",
        "corpus_username": "prav2702",
        "gitlab_username": "prav2702",
        "global_username": "praveenaveeranki@gmail.com",
        "global_email": "praveenaveeranki@gmail.com",
        "date_of_joining": "2026-01-05",
        "institution_name": "ICFAI University",
        "role": "intern",
        "team_name": "Team2Mates",
    },
    {
        "name": "Mukthanand Reddy M",
        "corpus_username": "mukthanand21",
        "gitlab_username": "mukthanandreddy21",
        "global_username": "Mukthanand",
        "global_email": "mukthanandreddy21@gmail.com",
        "date_of_joining": "2026-01-05",
        "institution_name": "ICFAI University",
        "role": "intern",
        "team_name": "Trishul",
    },
    {
        "name": "Banuri Koushik Reddy",
        "corpus_username": "koushik_18",
        "gitlab_username": "koushik_18",
        "global_username": "B. Koushik Reddy",
        "global_email": "koushikreddybanuri@gmail.com",
        "date_of_joining": "2026-01-05",
        "institution_name": "ICFAI University",
        "role": "intern",
        "team_name": "TrioForce",
    },
    {
        # A different intern who happens to share the same name as entry #2
        "name": "Lagichetty Kushal",
        "corpus_username": "lagichettykushal",
        "gitlab_username": "kushal",
        "global_username": "LagichettyKushal",
        "global_email": "lagichettykushal@gmail.com",
        "date_of_joining": "2026-01-05",
        "institution_name": "ICFAI University",
        "role": "intern",
        "team_name": "Trishul",
    },
]

# Corpus usernames of users who are assigned as mentors for the batch.
# Role field in USERS above controls the DB role column (admin/intern/mentor).
MENTOR_CORPUS_USERNAMES = ["bhavitha", "saikrishna_b"]


def parse_args() -> argparse.Namespace:
    p = argparse.ArgumentParser(description="Seed the PostgreSQL database with the ICFAI 2026 roster.")
    p.add_argument("--dry-run", action="store_true", help="Print what would be seeded without writing to the DB.")
    return p.parse_args()


def main() -> int:
    args = parse_args()

    if args.dry_run:
        print(f"[dry-run] batch: {BATCH_NAME} (start: {BATCH_START_DATE})")
        print(f"[dry-run] teams ({len(TEAMS)}): {', '.join(t['name'] for t in TEAMS)}")
        print(f"[dry-run] users ({len(USERS)}):")
        for u in USERS:
            print(f"  {u['corpus_username']:30s} | {u['role']:6s} | team: {u.get('team_name', '—')}")
        print(f"[dry-run] mentors: {', '.join(MENTOR_CORPUS_USERNAMES)}")
        return 0

    # pyrefly: ignore [missing-module-attribute]
    from internship_activity_tracker.application.seed_service import seed_all
    from internship_activity_tracker.infrastructure.database import get_session

    with get_session() as session:
        stats = seed_all(
            session,
            batch_name=BATCH_NAME,
            batch_start_date=BATCH_START_DATE,
            teams=TEAMS,
            users=USERS,
            mentor_corpus_usernames=MENTOR_CORPUS_USERNAMES,
        )

    print(f"batch_name         = {BATCH_NAME}")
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
