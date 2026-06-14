from __future__ import annotations

import argparse
import os
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SRC = ROOT / "src"
for candidate in (ROOT, SRC):
    value = str(candidate)
    if value not in sys.path:
        sys.path.insert(0, value)

from internship_activity_tracker.application.seed_service import seed_demo_data  # noqa: E402
from internship_activity_tracker.infrastructure.database import _DB_PATH, get_session, init_db  # noqa: E402


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Seed backend with an advanced demo batch.")
    parser.add_argument(
        "--batch-name",
        default="Demo Batch 2024",
        help="Batch name to create (default: Demo Batch 2024)",
    )
    parser.add_argument(
        "--reset",
        action="store_true",
        help="Delete the existing database file before seeding for a fresh start",
    )
    return parser.parse_args()


def main() -> int:
    args = parse_args()

    if args.reset:
        if os.path.exists(_DB_PATH):
            print(f"Resetting database: removing {_DB_PATH}")
            os.remove(_DB_PATH)
        else:
            print(f"No existing database found at {_DB_PATH}")

    print("Initializing database...")
    init_db()
    
    print(f"Seeding demo data for '{args.batch_name}'...")
    with get_session() as session:
        stats = seed_demo_data(session, batch_name=args.batch_name)
        
    print("\nSeeding results:")
    print(f"  Batch created:       {stats.batch_created}")
    print(f"  Users created:       {stats.users_created}")
    print(f"  Teams created:       {stats.teams_created}")
    print(f"  Memberships created: {stats.memberships_created}")
    print(f"  Mentor assignments:  {stats.mentor_assignments}")
    
    print("\nDone!")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
