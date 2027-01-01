"""Build data/places.tsv.gz from a GeoNames dump (stdlib only).

    uv run python -m modules.travelling.scripts.build_places cities15000.txt countryInfo.txt out.gz

Source: https://download.geonames.org/export/dump/ (cities15000.zip, countryInfo.txt), CC BY 4.0.
"""

import csv
import gzip
import sys
from pathlib import Path


def country_names(path: Path) -> dict[str, str]:
    names: dict[str, str] = {}
    for line in path.read_text(encoding="utf-8").splitlines():
        if not line or line.startswith("#"):
            continue
        cols = line.split("\t")
        names[cols[0]] = cols[4]
    return names


def build(cities: Path, countries: Path, out: Path) -> int:
    names = country_names(countries)
    rows: list[tuple[str, ...]] = []
    with cities.open(encoding="utf-8", newline="") as fh:
        for cols in csv.reader(fh, delimiter="\t", quoting=csv.QUOTE_NONE):
            cc = cols[8]
            rows.append(
                (
                    cols[0],
                    cols[1],
                    cols[2],
                    cc,
                    names.get(cc, cc),
                    f"{float(cols[4]):.5f}",
                    f"{float(cols[5]):.5f}",
                    cols[14] or "0",
                )
            )
    rows.sort(key=lambda r: (-int(r[7]), int(r[0])))
    # mtime=0 keeps the archive byte-identical between builds of the same input.
    with (
        out.open("wb") as raw,
        gzip.GzipFile(fileobj=raw, mode="wb", compresslevel=9, mtime=0) as gz,
    ):
        gz.write("".join("\t".join(r) + "\n" for r in rows).encode("utf-8"))
    return len(rows)


def main(argv: list[str]) -> int:
    if len(argv) != 3:
        print(__doc__)  # noqa: T201
        return 2
    count = build(Path(argv[0]), Path(argv[1]), Path(argv[2]))
    print(f"{count} places")  # noqa: T201
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
