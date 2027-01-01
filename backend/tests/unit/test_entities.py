"""Modules publish entities to each other through core, never by importing one another."""

import uuid
from collections.abc import Iterable
from types import SimpleNamespace

from sqlalchemy import MetaData
from sqlalchemy.orm import Session

from app.core.entities import Entities, get_entities
from app.core.modules import EntityRef, ModuleSpec


class Things:
    def __init__(self, title: str) -> None:
        self.title = title

    def list(self, db: Session, user_id: uuid.UUID) -> list[EntityRef]:
        return [EntityRef(id=uuid.UUID(int=1), title=self.title)]

    def get(
        self, db: Session, user_id: uuid.UUID, ids: Iterable[uuid.UUID]
    ) -> dict[uuid.UUID, EntityRef]:
        return {}


def spec(id: str, **entities: Things) -> ModuleSpec:
    return ModuleSpec(id=id, label=id, routers=[], metadata=MetaData(), entities=entities)


def test_modules_publish_nothing_by_default() -> None:
    assert ModuleSpec(id="x", label="X", routers=[], metadata=MetaData()).entities == {}


def test_kinds_of_enabled_modules_are_found() -> None:
    things = Things("a")
    registry = Entities([spec("one", **{"one.thing": things}), spec("two")])
    assert registry.provider("one.thing") is things
    assert registry.provider("two.thing") is None
    assert registry.provider("nope") is None


def test_first_module_wins_a_duplicate_kind() -> None:
    first, second = Things("first"), Things("second")
    registry = Entities([spec("a", **{"k": first}), spec("b", **{"k": second})])
    assert registry.provider("k") is first


def test_dependency_reads_the_apps_enabled_modules() -> None:
    things = Things("a")
    app = SimpleNamespace(state=SimpleNamespace(modules=[spec("one", **{"one.thing": things})]))
    assert get_entities(SimpleNamespace(app=app)).provider("one.thing") is things  # type: ignore[arg-type]
    bare = SimpleNamespace(app=SimpleNamespace(state=SimpleNamespace()))
    assert get_entities(bare).provider("one.thing") is None  # type: ignore[arg-type]
