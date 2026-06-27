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

from internship_activity_tracker.application.prune_service import prune_to_single_user  # noqa: E402
from internship_activity_tracker.infrastructure.database import get_session, resolve_database_url  # noqa: E402


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Prune the configured database down to a single user.")
    parser.add_argument("--corpus-username", required=True, help="Corpus username to keep")
    parser.add_argument(
        "--allow-sqlite",
        action="store_true",
        help="Allow pruning a SQLite database instead of refusing for safety",
    )
    return parser.parse_args()


def main() -> None:
    args = parse_args()
    database_url = resolve_database_url()
    if database_url.startswith("sqlite") and not args.allow_sqlite:
        raise SystemExit("Refusing to prune a SQLite database without --allow-sqlite")

    with get_session() as session:
        summary = prune_to_single_user(session, corpus_username=args.corpus_username)

    print(f"database_url={database_url}")
    print(f"kept_user_id={summary.kept_user_id}")
    print(f"kept_corpus_username={summary.kept_corpus_username}")
    print(f"deleted_users={summary.deleted_users}")
    print(f"remaining_users={summary.remaining_users}")
    print(f"remaining_teams={summary.remaining_teams}")
    print(f"remaining_batches={summary.remaining_batches}")
    print(f"remaining_memberships={summary.remaining_memberships}")
    print(f"kept_team_names={','.join(summary.kept_team_names)}")
    print(f"kept_batch_names={','.join(summary.kept_batch_names)}")


if __name__ == "__main__":
    main()
