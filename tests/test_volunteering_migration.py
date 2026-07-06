from __future__ import annotations

import importlib.util
from pathlib import Path


def _load_migration():
    path = Path("alembic/versions/20261027_000001_add_volunteering.py")
    spec = importlib.util.spec_from_file_location("add_volunteering_migration", path)
    assert spec is not None
    module = importlib.util.module_from_spec(spec)
    assert spec.loader is not None
    spec.loader.exec_module(module)
    return module


def test_volunteering_migration_creates_and_drops_required_table(monkeypatch):
    migration = _load_migration()
    calls = []

    monkeypatch.setattr(
        migration.op, "create_table", lambda *args, **kwargs: calls.append(("create_table", args, kwargs))
    )
    monkeypatch.setattr(
        migration.op, "create_index", lambda *args, **kwargs: calls.append(("create_index", args, kwargs))
    )
    monkeypatch.setattr(migration.op, "drop_index", lambda *args, **kwargs: calls.append(("drop_index", args, kwargs)))
    monkeypatch.setattr(migration.op, "drop_table", lambda *args, **kwargs: calls.append(("drop_table", args, kwargs)))

    assert migration.revision == "20261027_000001"
    assert migration.down_revision == "20261026_000001"

    migration.upgrade()
    create_table = calls[0]
    assert create_table[0] == "create_table"
    assert create_table[1][0] == "volunteering"
    column_names = [column.name for column in create_table[1][1:]]
    assert column_names == [
        "id",
        "user_id",
        "organization",
        "role",
        "cause",
        "start_date",
        "end_date",
        "description",
    ]
    assert calls[1] == ("create_index", ("ix_volunteering_user_id", "volunteering", ["user_id"]), {})

    calls.clear()
    migration.downgrade()
    assert calls == [
        ("drop_index", ("ix_volunteering_user_id", "volunteering"), {}),
        ("drop_table", ("volunteering",), {}),
    ]
