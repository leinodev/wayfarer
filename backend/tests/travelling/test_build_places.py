"""The dataset builder turns a GeoNames dump into the bundled, population-ranked TSV."""

import gzip
from pathlib import Path

from modules.travelling.scripts.build_places import build, main
from modules.travelling.services.places import load_index


def _city(gid: int, name: str, ascii_name: str, lat: str, lon: str, cc: str, pop: str) -> str:
    cols = [str(gid), name, ascii_name, "alt", lat, lon, "P", "PPL", cc, "", "", "", "", ""]
    return "\t".join([*cols, pop, "", "0", "Europe/X", "2026-01-01"])


def test_build_writes_a_loadable_ranked_file(tmp_path: Path) -> None:
    cities = tmp_path / "cities.txt"
    cities.write_text(
        _city(1, "Smallton", "Smallton", "10.123456", "20.5", "XA", "20000")
        + "\n"
        + _city(2, "Bigville", "Bigville", "-1", "-2", "XB", "900000")
        + "\n"
        + _city(3, "Nowhere", "Nowhere", "0", "0", "ZZ", "")
        + "\n",
        encoding="utf-8",
    )
    countries = tmp_path / "countries.txt"
    countries.write_text("#ISO\tx\n\nXA\tXAA\t1\tXA\tExampleland\nXB\tXBB\t2\tXB\tSampleland\n")
    out = tmp_path / "places.tsv.gz"

    assert build(cities, countries, out) == 3
    lines = gzip.decompress(out.read_bytes()).decode().splitlines()
    assert lines[0].split("\t") == [
        "2",
        "Bigville",
        "Bigville",
        "XB",
        "Sampleland",
        "-1.00000",
        "-2.00000",
        "900000",
    ]
    assert lines[1].split("\t")[4:6] == ["Exampleland", "10.12346"]
    # Unknown countries fall back to the code; a blank population counts as 0.
    assert lines[2].split("\t")[3:5] == ["ZZ", "ZZ"]
    assert lines[2].split("\t")[7] == "0"
    assert [p.name for p in load_index(out).search("bi", 5)] == ["Bigville"]
    # Byte-identical rebuilds.
    first = out.read_bytes()
    build(cities, countries, out)
    assert out.read_bytes() == first


def test_main_usage(capsys) -> None:  # type: ignore[no-untyped-def]
    assert main([]) == 2
    assert "build_places" in capsys.readouterr().out
