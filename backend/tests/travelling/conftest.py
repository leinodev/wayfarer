"""Travelling tests run against an app with the module switched on and its own tables created."""

from collections.abc import Iterator

import pytest
from fastapi import FastAPI
from sqlalchemy import Engine
from sqlalchemy.orm import Session

from app.api.deps import get_db
from app.core.storage import get_storage
from app.main import create_app
from modules.travelling.db import TrvBase
from modules.travelling.deps import get_places_index
from modules.travelling.services.places import Place, PlaceIndex
from tests.fakes import FakeStorage

PLACES = [
    Place(2267057, "Lisbon", "Lisbon", "PT", "Portugal", 38.71667, -9.13333, 517802),
    Place(2735943, "Porto", "Porto", "PT", "Portugal", 41.14961, -8.61099, 249633),
    Place(2867714, "München", "Munchen", "DE", "Germany", 48.13743, 11.57549, 1260391),
    Place(2950159, "Berlin", "Berlin", "DE", "Germany", 52.52437, 13.41053, 3426354),
    Place(2643743, "London", "London", "GB", "United Kingdom", 51.50853, -0.12574, 8961989),
    Place(6058560, "London", "London", "CA", "Canada", 42.98339, -81.23304, 346765),
    Place(3117735, "Madrid", "Madrid", "ES", "Spain", 40.4165, -3.70256, 3255944),
    Place(
        5368361, "Los Angeles", "Los Angeles", "US", "United States", 34.05223, -118.24368, 3971883
    ),
    Place(2510911, "Sevilla", "Sevilla", "ES", "Spain", 37.38283, -5.97317, 703206),
    Place(3110044, "San Sebastián", "San Sebastian", "ES", "Spain", 43.31283, -1.97499, 185357),
]


@pytest.fixture(scope="session", autouse=True)
def travelling_tables(engine: Engine) -> Iterator[None]:
    # The module's tables live on their own metadata, so the core fixture never creates them.
    TrvBase.metadata.drop_all(engine)
    TrvBase.metadata.create_all(engine)
    yield


@pytest.fixture
def app(db: Session, storage: FakeStorage) -> FastAPI:
    application = create_app(modules=["travelling"])
    application.dependency_overrides[get_storage] = lambda: storage
    application.dependency_overrides[get_places_index] = lambda: PlaceIndex(PLACES)

    def _test_db() -> Iterator[Session]:
        request_tx = db.begin_nested()
        try:
            yield db
            request_tx.commit()
        except Exception:
            request_tx.rollback()
            raise

    application.dependency_overrides[get_db] = _test_db
    return application
