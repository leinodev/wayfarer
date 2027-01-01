"""Finance tables are independent of core: no foreign keys either way, separate metadata."""

from pathlib import Path

import app.models  # noqa: F401  (register every core table)
from app.db.base import Base
from modules.finances import models  # noqa: F401  (register every finance table)
from modules.finances.db import FinBase
from modules.finances.module import SPEC


def test_finance_tables_use_their_own_metadata() -> None:
    fin = set(FinBase.metadata.tables)
    assert fin
    assert all(name.startswith("fin_") for name in fin)
    assert not any(name.startswith("fin_") for name in Base.metadata.tables)
    assert SPEC.metadata is FinBase.metadata


def test_no_finance_table_references_core() -> None:
    targets = {
        fk.column.table.name
        for table in FinBase.metadata.tables.values()
        for fk in table.foreign_keys
    }
    assert targets
    assert all(t.startswith("fin_") for t in targets), targets


def test_no_core_table_references_finances() -> None:
    for table in Base.metadata.tables.values():
        for fk in table.foreign_keys:
            assert not fk.target_fullname.startswith("fin_"), (table.name, fk.target_fullname)


def test_module_ships_its_own_migration_history() -> None:
    assert SPEC.migrations_ini is not None
    assert SPEC.migrations_ini.is_file()
    env = (SPEC.migrations_ini.parent / "migrations" / "env.py").read_text()
    assert 'version_table="alembic_version_finances"' in env
    versions = list((SPEC.migrations_ini.parent / "migrations" / "versions").glob("f*.py"))
    assert versions


def test_core_alembic_env_only_sees_core_tables() -> None:
    core_env = Path(__file__).resolve().parents[2] / "alembic" / "env.py"
    assert "modules" not in core_env.read_text()


def test_enabling_the_module_keeps_core_schema_names() -> None:
    """A module schema named like a core one would rename the core type in generated clients."""
    from app.main import create_app

    def names(modules: list[str]) -> set[str]:
        return set(create_app(modules=modules).openapi()["components"]["schemas"])

    core, with_module = names([]), names(["finances"])
    assert core <= with_module
    assert not [n for n in with_module if "__" in n]
