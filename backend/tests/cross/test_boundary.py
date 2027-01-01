"""Finances and Travelling never import each other; they meet only through core contracts."""

import ast
from pathlib import Path

import pytest

import modules.finances as finances
import modules.travelling as travelling
from modules.finances.services.trips import TRIP
from modules.travelling.module import SPEC as TRAVELLING

PACKAGES = {
    "finances": Path(finances.__file__).parent,
    "travelling": Path(travelling.__file__).parent,
}


def imported(path: Path) -> set[str]:
    names: set[str] = set()
    for node in ast.walk(ast.parse(path.read_text())):
        if isinstance(node, ast.Import):
            names |= {a.name for a in node.names}
        elif isinstance(node, ast.ImportFrom) and node.module:
            names.add(node.module)
    return names


@pytest.mark.parametrize(("own", "other"), [("finances", "travelling"), ("travelling", "finances")])
def test_modules_do_not_import_each_other(own: str, other: str) -> None:
    offenders = [
        str(path.relative_to(PACKAGES[own]))
        for path in PACKAGES[own].rglob("*.py")
        if any(n == f"modules.{other}" or n.startswith(f"modules.{other}.") for n in imported(path))
    ]
    assert offenders == []


def test_both_sides_name_the_trip_kind_alike() -> None:
    assert TRIP in TRAVELLING.entities
