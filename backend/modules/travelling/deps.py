from functools import cache
from typing import Annotated

from fastapi import Depends

from modules.travelling.services.places import PlaceIndex, load_index


@cache
def _bundled_index() -> PlaceIndex:
    return load_index()


def get_places_index() -> PlaceIndex:
    """The bundled place list, loaded once on first search. Overridden in tests."""
    return _bundled_index()


PlacesDep = Annotated[PlaceIndex, Depends(get_places_index)]
