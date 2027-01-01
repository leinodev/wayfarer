"""Modules reach each other's entities only through here, by kind, never by importing each other.

A module publishes `ModuleSpec.entities = {"travelling.trip": provider}`; another asks for the
provider of a kind and gets None when the publishing module is not enabled.
"""

import logging
from collections.abc import Iterable
from typing import Annotated

from fastapi import Depends, Request

from app.core.modules import EntityProvider, ModuleSpec

logger = logging.getLogger(__name__)


class Entities:
    def __init__(self, specs: Iterable[ModuleSpec]) -> None:
        self._providers: dict[str, EntityProvider] = {}
        for spec in specs:
            for kind, provider in spec.entities.items():
                if kind in self._providers:
                    logger.warning("entity_kind_duplicate", extra={"kind": kind})
                    continue
                self._providers[kind] = provider

    def provider(self, kind: str) -> EntityProvider | None:
        return self._providers.get(kind)


def get_entities(request: Request) -> Entities:
    return Entities(getattr(request.app.state, "modules", []))


EntitiesDep = Annotated[Entities, Depends(get_entities)]
