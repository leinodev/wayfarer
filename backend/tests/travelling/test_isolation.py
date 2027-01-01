"""Travelling tables are independent of core and of other modules: no foreign keys, own metadata."""

import ast
from pathlib import Path

import app.models  # noqa: F401  (register every core table)
import modules.travelling as package
from app.db.base import Base
from modules.travelling import models  # noqa: F401  (register every travelling table)
from modules.travelling.db import TrvBase
from modules.travelling.module import SPEC

PACKAGE = Path(package.__file__).parent


def test_travelling_tables_use_their_own_metadata() -> None:
    trv = set(TrvBase.metadata.tables)
    assert trv == {"trv_trips", "trv_stops", "trv_trip_ends", "trv_trip_goals", "trv_goal_places"}
    assert not any(name.startswith("trv_") for name in Base.metadata.tables)
    assert SPEC.metadata is TrvBase.metadata


def test_no_travelling_table_references_core() -> None:
    targets = {
        fk.column.table.name
        for table in TrvBase.metadata.tables.values()
        for fk in table.foreign_keys
    }
    assert targets
    assert all(t.startswith("trv_") for t in targets), targets


def test_no_core_table_references_travelling() -> None:
    for table in Base.metadata.tables.values():
        for fk in table.foreign_keys:
            assert not fk.target_fullname.startswith("trv_"), (table.name, fk.target_fullname)


def test_module_ships_its_own_migration_history() -> None:
    assert SPEC.migrations_ini is not None
    assert SPEC.migrations_ini.is_file()
    env = (SPEC.migrations_ini.parent / "migrations" / "env.py").read_text()
    assert 'version_table="alembic_version_travelling"' in env
    assert '"trv_"' in env


def test_module_never_imports_another_module() -> None:
    for path in PACKAGE.rglob("*.py"):
        tree = ast.parse(path.read_text())
        for node in ast.walk(tree):
            names = (
                [a.name for a in node.names]
                if isinstance(node, ast.Import)
                else [node.module or ""]
                if isinstance(node, ast.ImportFrom)
                else []
            )
            for name in names:
                assert not (
                    name.startswith("modules.") and not name.startswith("modules.travelling")
                ), (
                    path,
                    name,
                )
