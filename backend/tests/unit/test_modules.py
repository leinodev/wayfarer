"""The module contract: optional features are loaded by name and can never break core."""

import ast
import logging
from pathlib import Path

import pytest

from app.core import modules
from app.core.config import Settings
from app.core.modules import load_modules

BACKEND = Path(__file__).resolve().parents[2]


def test_module_list_splits_and_trims() -> None:
    assert Settings(modules=" finances, ,other ").module_list == ["finances", "other"]
    assert Settings(modules="").module_list == []


def test_loads_a_known_module(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setitem(modules.KNOWN_MODULES, "fake", "tests.unit.fake_module")
    [spec] = load_modules(["fake"])
    assert (spec.id, spec.label) == ("fake", "Fake")


def test_a_broken_module_is_logged_and_skipped(
    monkeypatch: pytest.MonkeyPatch, caplog: pytest.LogCaptureFixture
) -> None:
    monkeypatch.setitem(modules.KNOWN_MODULES, "boom", "tests.unit.does_not_exist")
    with caplog.at_level(logging.ERROR):
        assert load_modules(["boom"]) == []
    [record] = [r for r in caplog.records if r.getMessage() == "module_load_failed"]
    assert record.__dict__["module_id"] == "boom"


def test_unknown_modules_are_ignored(caplog: pytest.LogCaptureFixture) -> None:
    with caplog.at_level(logging.WARNING):
        assert load_modules(["nope"]) == []
    assert any(r.getMessage() == "module_unknown" for r in caplog.records)


def test_each_module_loads_once(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setitem(modules.KNOWN_MODULES, "fake", "tests.unit.fake_module")
    assert [s.id for s in load_modules(["fake", "fake"])] == ["fake"]


def _imports(path: Path) -> set[str]:
    names: set[str] = set()
    for node in ast.walk(ast.parse(path.read_text())):
        if isinstance(node, ast.Import):
            names |= {alias.name for alias in node.names}
        elif isinstance(node, ast.ImportFrom) and node.module:
            names.add(node.module)
    return names


def test_core_never_imports_module_code() -> None:
    """Modules depend on core, never the other way round; the loader imports them by string."""
    files = [*(BACKEND / "app").rglob("*.py"), *(BACKEND / "scripts").rglob("*.py")]
    assert files
    offenders = {
        str(f.relative_to(BACKEND))
        for f in files
        if any(n == "modules" or n.startswith("modules.") for n in _imports(f))
    }
    assert offenders == set()
