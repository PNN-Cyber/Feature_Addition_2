import os
import sys
from pathlib import Path
from unittest.mock import MagicMock

import pytest

# Some third-party dependencies may not be installed in test/CI environments;
# provide stubs so modules that transitively import them can load.
_MISSING_MODULE_STUBS = {
    "msgspec": MagicMock,
    "glabflow": None,  # handled below
}

for _mod_name, _factory in _MISSING_MODULE_STUBS.items():
    if _mod_name not in sys.modules:
        sys.modules[_mod_name] = MagicMock() if _factory is None else _factory()

# glabflow is not always installed in test environments; provide a stub so
# modules that transitively import it (e.g. batch.py → leaderboard_service
# → performance_export_service) can be loaded during test collection.
if isinstance(sys.modules.get("glabflow"), MagicMock):
    import types

    def _glabflow_submodule(name: str) -> types.ModuleType:
        mod = types.ModuleType(name)
        mod.__path__ = []
        mod.__package__ = name
        return mod

    _glabflow = _glabflow_submodule("glabflow")

    # glabflow._errors
    _errors = _glabflow_submodule("glabflow._errors")
    _errors.ForbiddenError = type("ForbiddenError", (Exception,), {})

    # glabflow._retry
    _retry = _glabflow_submodule("glabflow._retry")
    _retry.default_retry = MagicMock()
    _retry.make_retry = MagicMock()

    # glabflow.graphql
    _graphql = _glabflow_submodule("glabflow.graphql")
    _graphql.GraphQLClient = MagicMock
    _graphql.get_merge_request_commits = MagicMock()

    # glabflow.graphql.builder
    _builder = _glabflow_submodule("glabflow.graphql.builder")
    _builder.query = MagicMock()

    # glabflow.graphql.rest_cache
    _rest_cache = _glabflow_submodule("glabflow.graphql.rest_cache")
    _rest_cache.RestCache = MagicMock

    # glabflow.models
    _models = _glabflow_submodule("glabflow.models")

    # glabflow.models.issues
    _issues = _glabflow_submodule("glabflow.models.issues")
    _issues.Issue = MagicMock

    _glabflow.fanout = MagicMock()
    _glabflow.on_http_error = MagicMock()

    for mod_name, mod_obj in {
        "glabflow": _glabflow,
        "glabflow._errors": _errors,
        "glabflow._retry": _retry,
        "glabflow.graphql": _graphql,
        "glabflow.graphql.builder": _builder,
        "glabflow.graphql.rest_cache": _rest_cache,
        "glabflow.models": _models,
        "glabflow.models.issues": _issues,
    }.items():
        sys.modules[mod_name] = mod_obj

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
    "test_mentor_access_service.py",
    "test_mentor_groups.py",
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
