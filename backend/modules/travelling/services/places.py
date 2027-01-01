"""Offline place search over the bundled GeoNames list (cities over 15k people, CC BY 4.0).

Nothing typed into the search ever leaves the machine.
"""

import csv
import gzip
import unicodedata
from collections.abc import Sequence
from dataclasses import dataclass
from pathlib import Path

DATA_PATH = Path(__file__).resolve().parent.parent / "data" / "places.tsv.gz"
COLUMNS = (
    "geoname_id", "name", "ascii_name", "country_code", "country_name", "lat", "lon", "population",
)  # fmt: skip


@dataclass(frozen=True, slots=True)
class Place:
    geoname_id: int
    name: str
    ascii_name: str
    country_code: str
    country_name: str
    lat: float
    lon: float
    population: int


def normalise(text: str) -> str:
    """Case- and accent-insensitive form with single spaces: "  São  Paulo " -> "sao paulo"."""
    decomposed = unicodedata.normalize("NFKD", text)
    stripped = "".join(c for c in decomposed if not unicodedata.combining(c))
    return " ".join(stripped.casefold().split())


class PlaceIndex:
    """Places ranked by population; a query matches a name prefix first, then a word prefix."""

    def __init__(self, places: Sequence[Place]):
        ranked = sorted(places, key=lambda p: -p.population)
        self._rows = [(p, {normalise(p.name), normalise(p.ascii_name)}) for p in ranked]

    def __len__(self) -> int:
        return len(self._rows)

    def search(self, query: str, limit: int) -> list[Place]:
        q = normalise(query)
        if not q:
            return []
        prefix: list[Place] = []
        word: list[Place] = []
        for place, keys in self._rows:
            if any(k.startswith(q) for k in keys):
                prefix.append(place)
                if len(prefix) >= limit:
                    break
            elif len(word) < limit and any(f" {q}" in f" {k}" for k in keys):
                word.append(place)
        return (prefix + word)[:limit]


def load_index(path: Path = DATA_PATH) -> PlaceIndex:
    with gzip.open(path, "rt", encoding="utf-8", newline="") as fh:
        reader = csv.reader(fh, delimiter="\t", quoting=csv.QUOTE_NONE)
        places = [
            Place(
                geoname_id=int(row[0]),
                name=row[1],
                ascii_name=row[2],
                country_code=row[3],
                country_name=row[4],
                lat=float(row[5]),
                lon=float(row[6]),
                population=int(row[7]),
            )
            for row in reader
        ]
    return PlaceIndex(places)
