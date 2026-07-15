from __future__ import annotations

import os
import sys
from pathlib import Path

# Load env variables from backend root directory
_BACKEND_DIR = Path(__file__).resolve().parents[2]
try:
    from dotenv import load_dotenv

    load_dotenv(_BACKEND_DIR / ".env", override=True)
except ImportError:
    pass

# Ensure backend and src directories are in the import path
for _p in (str(_BACKEND_DIR), os.path.join(str(_BACKEND_DIR), "src")):
    if _p not in sys.path:
        sys.path.insert(0, _p)

from .db_bootstrap import initialize_runtime_database  # noqa: E402


def main() -> None:
    initialize_runtime_database()


if __name__ == "__main__":
    main()
