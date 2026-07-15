from __future__ import annotations

import app._path  # noqa: F401

from .db_bootstrap import initialize_runtime_database


def main() -> None:
    initialize_runtime_database()


if __name__ == "__main__":
    main()
