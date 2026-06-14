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

from internship_activity_tracker.application.seed_service import DEFAULT_BATCH_NAME, seed_frontend_csvs  # noqa: E402
from internship_activity_tracker.infrastructure.database import get_session, init_db  # noqa: E402


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Seed backend SQLite DB with one local test batch.")
    parser.add_argument(
        "--batch-name",
        default=DEFAULT_BATCH_NAME,
        help="Batch name to create or reuse for local testing",
    )
    return parser.parse_args()


def main() -> int:
    args = parse_args()
    init_db()
    with get_session() as session:
        stats = seed_frontend_csvs(
            session,
            batch_name=args.batch_name,
        )
    print(
        "\n".join(
            [
                f"batch_name={args.batch_name}",
                f"batch_created={stats.batch_created}",
            ]
        )
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
