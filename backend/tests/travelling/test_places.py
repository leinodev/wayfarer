"""Offline place search over the bundled GeoNames list: no request ever leaves the machine."""

from fastapi.testclient import TestClient

from modules.travelling.services.places import DATA_PATH, PlaceIndex, load_index, normalise
from tests.travelling.conftest import PLACES

API = "/api/travelling/places"


def test_normalise_folds_case_and_diacritics() -> None:
    assert normalise("  São  Paulo ") == "sao paulo"
    assert normalise("MÜNCHEN") == "munchen"


def test_prefix_matches_rank_by_population() -> None:
    index = PlaceIndex(PLACES)
    assert [p.country_code for p in index.search("london", 10)] == ["GB", "CA"]


def test_prefix_before_substring() -> None:
    index = PlaceIndex(PLACES)
    names = [p.name for p in index.search("se", 10)]
    # "Sevilla" starts with "se"; "San Sebastián" only has a word starting with it.
    assert names[0] == "Sevilla"
    assert "San Sebastián" in names


def test_search_api(auth_client: TestClient) -> None:
    r = auth_client.get(API, params={"q": "lis"})
    assert r.status_code == 200, r.text
    first = r.json()[0]
    assert first == {
        "geoname_id": 2267057,
        "name": "Lisbon",
        "country_code": "PT",
        "country_name": "Portugal",
        "lat": 38.71667,
        "lon": -9.13333,
    }


def test_diacritics_either_way(auth_client: TestClient) -> None:
    for q in ("münchen", "munchen", "MUNCH"):
        assert auth_client.get(API, params={"q": q}).json()[0]["name"] == "München"


def test_limit(auth_client: TestClient) -> None:
    r = auth_client.get(API, params={"q": "lo", "limit": 1})
    assert len(r.json()) == 1
    assert auth_client.get(API, params={"q": "lo", "limit": 21}).status_code == 422


def test_query_too_short(auth_client: TestClient) -> None:
    assert auth_client.get(API, params={"q": "l"}).status_code == 422


def test_no_match_is_empty(auth_client: TestClient) -> None:
    assert auth_client.get(API, params={"q": "zzzzqq"}).json() == []


def test_requires_sign_in(client: TestClient) -> None:
    assert client.get(API, params={"q": "lis"}).status_code == 401


def test_bundled_dataset_loads() -> None:
    index = load_index(DATA_PATH)
    assert len(index) > 20_000
    lisbon = index.search("lisbon", 1)[0]
    assert (lisbon.country_code, round(lisbon.lat), round(lisbon.lon)) == ("PT", 39, -9)
