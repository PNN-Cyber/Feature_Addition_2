from __future__ import annotations

import argparse
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SRC = ROOT / "src"
for candidate in (ROOT, SRC):
    value = str(candidate)
    if value not in sys.path:
        sys.path.insert(0, value)

# ── ICFAI 2026 intern roster ──────────────────────────────────────────────────

ICFAI_BATCH_NAME = "ICFAI 2026"
ICFAI_BATCH_START = "2026-01-05"

ICFAI_INTERNS = [
    {
        "team_name": "Trinity",
        "name": "Praneeth Ashish",
        "gitlab_username": "praneethashish",
        "corpus_username": "praneethashish",
        "global_username": "praneethashish",
        "global_email": "praneeth.ashish@gmail.com",
        "date_of_joining": "1/5/2026",
        "college_name": "ICFAI University",
    },
    {
        "team_name": "Magnum",
        "name": "Lagichetty Kushal",
        "gitlab_username": "LagichettyKushal",
        "corpus_username": "LagichettyKushal",
        "global_username": "LagichettyKushal",
        "global_email": "lagichettykushal@gmail.com",
        "date_of_joining": "1/5/2026",
        "college_name": "ICFAI University",
    },
    {
        "team_name": "Code Dev",
        "name": "Bandari Sri Latha",
        "gitlab_username": "srilathabandari",
        "corpus_username": "srilatha",
        "global_username": "srilathabandari",
        "global_email": "srilathabandari18@gmail.com",
        "date_of_joining": "2/20/2026",
        "college_name": "ICFAI University",
    },
    {
        "team_name": "Core",
        "name": "Mondyagu Abhilash",
        "gitlab_username": "Abhilash653",
        "corpus_username": "abhilash653",
        "global_username": "mondyaguabhilash",
        "global_email": "mondyaguabhilash@gmail.com",
        "date_of_joining": "1/5/2026",
        "college_name": "ICFAI University",
    },
    {
        "team_name": "Core",
        "name": "Patlolla Laxman Reddy",
        "gitlab_username": "laxmanreddyptlolla",
        "corpus_username": "laxman_reddy_patlolla",
        "global_username": "Lakshman Reddy Patlolla",
        "global_email": "patlollalakshmanreddy15@gmail.com",
        "date_of_joining": "1/5/2026",
        "college_name": "ICFAI University",
    },
    {
        "team_name": "Magnum",
        "name": "Lakshy Yarlagadda",
        "gitlab_username": "Lakshy",
        "corpus_username": "lakshy",
        "global_username": "Lakshy",
        "global_email": "lakshyyarlagadda1@gmail.com",
        "date_of_joining": "1/5/2026",
        "college_name": "ICFAI University",
    },
    {
        "team_name": "Trinity",
        "name": "k greeshma reddy",
        "gitlab_username": "kanukuntagreeshma2004",
        "corpus_username": "kgreeshmareddy2004",
        "global_username": "kanukuntagreeshma2004",
        "global_email": "kanukuntagreeshma2004@gmail.com",
        "date_of_joining": "5/1/2026",
        "college_name": "ICFAI University",
    },
    {
        "team_name": "Dev 3",
        "name": "K Mohana Sri Bhavitha",
        "gitlab_username": "MohanaSriBhavitha",
        "corpus_username": "bhavitha",
        "global_username": "Bhavitha_gitlab",
        "global_email": "mohanasribhavitha@gmail.com",
        "date_of_joining": "1/5/2026",
        "college_name": "ICFAI University",
    },
    {
        "team_name": "BrainStorm",
        "name": "Sathwika",
        "gitlab_username": "Sathwikareddy_Damanagari",
        "corpus_username": "sathwikareddy_damanagari",
        "global_username": "Sathwikareddy_Damanagari",
        "global_email": "sathvikar48@gmail.com",
        "date_of_joining": "1/5/2026",
        "college_name": "ICFAI University",
    },
    {
        "team_name": "Mind ops",
        "name": "R Satya Pranav",
        "gitlab_username": "Pranav_rs",
        "corpus_username": "pranav",
        "global_username": "Pranav_rs",
        "global_email": "pranavrayapureddy04@gmail.com",
        "date_of_joining": "1/5/2026",
        "college_name": "ICFAI University",
    },
    {
        "team_name": "Sudo",
        "name": "R Vandana",
        "gitlab_username": "vandana_rajuldev",
        "corpus_username": "vandana_rajuldev",
        "global_username": "vandana_rajuldev",
        "global_email": "vandanarajuldev@gmail.com",
        "date_of_joining": "1/5/2026",
        "college_name": "ICFAI University",
    },
    {
        "team_name": "BrainStorm",
        "name": "Sahasra",
        "gitlab_username": "Sahasraa",
        "corpus_username": "sahasra",
        "global_username": "Sahasraa",
        "global_email": "sahasrareddy0009@gmail.com",
        "date_of_joining": "1/5/2026",
        "college_name": "ICFAI University",
    },
    {
        "team_name": "Mind ops",
        "name": "Bhaskar Battula",
        "gitlab_username": "Bhaskar_Battula",
        "corpus_username": "bhaskar_battula",
        "global_username": "battulabhaskar543",
        "global_email": "battulabhaskar543@gmail.com",
        "date_of_joining": "1/5/2026",
        "college_name": "ICFAI University",
    },
    {
        "team_name": "Dev 3",
        "name": "B sai Krishna",
        "gitlab_username": "Saikrishna_b",
        "corpus_username": "saikrishna_b",
        "global_username": "Saikrishna_b",
        "global_email": "saikrishnabikkumala@gmail.com",
        "date_of_joining": "1/5/2026",
        "college_name": "ICFAI University",
    },
    {
        "team_name": "CodeDuo",
        "name": "D.Vaishnavi",
        "gitlab_username": "dasarajulavaishnavi04",
        "corpus_username": "vaishnavi",
        "global_username": "Vaishnavi",
        "global_email": "dasarajulavaishnavi04@gmail.com",
        "date_of_joining": "2/20/2026",
        "college_name": "ICFAI University",
    },
    {
        "team_name": "TrioForce",
        "name": "suma",
        "gitlab_username": "Suma2304",
        "corpus_username": "Suma2304",
        "global_username": "Suma2304",
        "global_email": "psumareddy230405@gmail.com",
        "date_of_joining": "1/5/2026",
        "college_name": "ICFAI University",
    },
    {
        "team_name": "Techops",
        "name": "prabhu kumari",
        "gitlab_username": "kumari123",
        "corpus_username": "kumari123",
        "global_username": "kumari123",
        "global_email": "kumari612005@gmail.com",
        "date_of_joining": "1/5/2026",
        "college_name": "ICFAI University",
    },
    {
        "team_name": "TechTitans",
        "name": "Prashanth",
        "gitlab_username": "prashanth0812",
        "corpus_username": "prashanth0812",
        "global_username": "prashanth0812",
        "global_email": "prashanthpittla0812@gmail.com",
        "date_of_joining": "2/20/2026",
        "college_name": "ICFAI University",
    },
    {
        "team_name": "VisionPair",
        "name": "ashrithakunjeti",
        "gitlab_username": "ashrithakunjeti",
        "corpus_username": "ashrithakunjeti",
        "global_username": "ashrithakunjeti",
        "global_email": "ashrithakunjeti@gmail.com",
        "date_of_joining": "2/20/2026",
        "college_name": "ICFAI University",
    },
    {
        "team_name": "Team2Mates",
        "name": "Veeranki Praveena",
        "gitlab_username": "prav2702",
        "corpus_username": "prav2702",
        "global_username": "praveenaveeranki@gmail.com",
        "global_email": "praveenaveeranki@gmail.com",
        "date_of_joining": "1/5/2026",
        "college_name": "ICFAI University",
    },
    {
        "team_name": "Trishul",
        "name": "Mukthanand Reddy M",
        "gitlab_username": "mukthanandreddy21",
        "corpus_username": "mukthanand21",
        "global_username": "Mukthanand",
        "global_email": "mukthanandreddy21@gmail.com",
        "date_of_joining": "1/5/2026",
        "college_name": "ICFAI University",
    },
    {
        "team_name": "TrioForce",
        "name": "Banuri Koushik Reddy",
        "gitlab_username": "koushik_18",
        "corpus_username": "koushik_18",
        "global_username": "B. Koushik Reddy",
        "global_email": "koushikreddybanuri@gmail.com",
        "date_of_joining": "1/5/2026",
        "college_name": "ICFAI University",
    },
]


def parse_args() -> argparse.Namespace:
    from internship_activity_tracker.application.seed_service import DEFAULT_BATCH_NAME

    parser = argparse.ArgumentParser(description="Seed backend SQLite DB with one local test batch.")
    parser.add_argument(
        "--batch-name",
        default=DEFAULT_BATCH_NAME,
        help="Batch name to create or reuse for local testing",
    )
    parser.add_argument(
        "--icfai",
        action="store_true",
        default=False,
        help="Also seed the ICFAI 2026 intern roster",
    )
    parser.add_argument(
        "--disable-team-changes",
        action="store_true",
        default=False,
        help="Set team_change_enabled=False on the batch",
    )
    parser.add_argument(
        "--fresh",
        action="store_true",
        default=False,
        help="Delete the existing database file before seeding (SQLite only)",
    )
    parser.add_argument(
        "--database-url",
        default=None,
        help="PostgreSQL connection string override (default: from DATABASE_URL env/.env)",
    )
    return parser.parse_args()


def main() -> int:
    import os as _os

    from internship_activity_tracker.application.seed_service import (
        seed_frontend_csvs,
        seed_intern_roster,
    )
    from internship_activity_tracker.infrastructure.database import Base, get_engine, get_session

    args = parse_args()
    team_change = not args.disable_team_changes

    if args.database_url:
        _os.environ["DATABASE_URL"] = args.database_url

    engine = get_engine()
    if args.fresh:
        if engine.url.drivername.startswith("sqlite"):
            db_path = engine.url.database
            if db_path is None:
                raise RuntimeError("No database path in engine URL")
            db_file = Path(db_path)
            if db_file.is_file():
                db_file.unlink()
                print(f"deleted: {db_file}")
        else:
            Base.metadata.drop_all(engine)
            print("dropped all tables")

    Base.metadata.create_all(engine)

    with get_session() as session:
        stats = seed_frontend_csvs(
            session,
            batch_name=args.batch_name,
            team_change_enabled=team_change,
        )
        print(f"batch_name={args.batch_name}")
        print(f"batch_created={stats.batch_created}")
        print(f"team_change_enabled={team_change}")

    if args.icfai:
        with get_session() as session:
            stats = seed_intern_roster(
                session,
                batch_name=ICFAI_BATCH_NAME,
                batch_start_date=ICFAI_BATCH_START,
                team_change_enabled=team_change,
                intern_rows=ICFAI_INTERNS,
            )
        print(f"\nbatch_name={ICFAI_BATCH_NAME}")
        print(f"batch_created={stats.batch_created}")
        print(f"team_change_enabled={team_change}")
        print(f"teams_created={stats.teams_created}")
        print(f"users_created={stats.users_created}")
        print(f"users_skipped={stats.users_skipped}")

    return 0


if __name__ == "__main__":
    raise SystemExit(main())
