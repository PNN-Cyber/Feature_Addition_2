import os
from pathlib import Path

import pytest

try:
    from dotenv import load_dotenv

    load_dotenv(Path(__file__).parent.parent / ".env", override=False)
except ImportError:
    pass


def _db_reachable() -> bool:
    url = os.environ.get("DATABASE_URL", "")
    if not url:
        return False
    try:
        from sqlalchemy import create_engine, text

        engine = create_engine(url, connect_args={"connect_timeout": 3})
        with engine.connect() as conn:
            conn.execute(text("SELECT 1"))
        engine.dispose()
        return True
    except Exception:
        return False


_DB_AVAILABLE = _db_reachable()

_DB_DEPENDENT_MODULES = {
    "test_application_services.py",
    "test_hackathon_router.py",
    "test_hackathon_service.py",
<<<<<<< Updated upstream
=======
    "test_leave_service.py",
>>>>>>> Stashed changes
    "test_mentor_access_service.py",
    "test_mentor_groups.py",
    "test_profile_service.py",
    "test_project_service.py",
    "test_prune_service.py",
    "test_seed_service.py",
    "test_taggable_interns.py",
    "test_team_service.py",
}


def pytest_collection_modifyitems(items: list) -> None:
    if _DB_AVAILABLE:
        return
    skip = pytest.mark.skip(reason="PostgreSQL not reachable — set DATABASE_URL to a running instance")
    for item in items:
        if Path(item.fspath).name in _DB_DEPENDENT_MODULES:
            item.add_marker(skip)


@pytest.fixture(scope="session", autouse=True)
def setup_database_extensions():
    url = os.environ.get("DATABASE_URL", "")
    if url:
        from sqlalchemy import create_engine, text

        try:
            engine = create_engine(url)
            with engine.begin() as conn:
                conn.execute(text("CREATE EXTENSION IF NOT EXISTS postgis"))
            engine.dispose()
        except Exception:
            pass
