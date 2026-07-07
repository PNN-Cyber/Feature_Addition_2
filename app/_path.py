from __future__ import annotations

import os
import sys

_BACKEND_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
_SRC_DIR = os.path.join(_BACKEND_DIR, "src")
for _path in (_BACKEND_DIR, _SRC_DIR):
    if _path not in sys.path:
        sys.path.insert(0, _path)

try:
    # pyrefly: ignore [missing-module-attribute]
    from dotenv import load_dotenv
except Exception:

    def load_dotenv(*_args, **_kwargs):
        return False


load_dotenv(os.path.join(_BACKEND_DIR, ".env"), override=True)
