from __future__ import annotations

from .db_bootstrap import initialize_runtime_database


def main() -> None:
    initialize_runtime_database()


if __name__ == "__main__":
    main()
