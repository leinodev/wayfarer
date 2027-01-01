"""Cross-module tests: an app with Finances and Travelling both on, and both modules' tables."""

from collections.abc import Iterator

import pytest
from fastapi import FastAPI
from sqlalchemy import Engine
from sqlalchemy.orm import Session

from app.api.deps import get_db
from app.core.storage import get_storage
from app.main import create_app
from modules.finances.db import FinBase
from modules.finances.deps import get_fx_provider
from modules.travelling.db import TrvBase
from tests.fakes import FakeStorage


@pytest.fixture(scope="session", autouse=True)
def module_tables(engine: Engine) -> Iterator[None]:
    for metadata in (FinBase.metadata, TrvBase.metadata):
        metadata.drop_all(engine)
        metadata.create_all(engine)
    yield


def _app(db: Session, storage: FakeStorage, modules: list[str]) -> FastAPI:
    application = create_app(modules=modules)
    application.dependency_overrides[get_storage] = lambda: storage
    application.dependency_overrides[get_fx_provider] = lambda: None

    def _test_db() -> Iterator[Session]:
        known = set(db.identity_map.keys())
        request_tx = db.begin_nested()
        try:
            yield db
            request_tx.commit()
        except Exception:
            request_tx.rollback()
            # Requests share this session; in the app each gets a fresh one. Forget what the
            # failed request loaded, or the next request finds rows its rollback took away.
            for key in set(db.identity_map.keys()) - known:
                db.expunge(db.identity_map[key])
            raise

    application.dependency_overrides[get_db] = _test_db
    return application


@pytest.fixture
def app(db: Session, storage: FakeStorage) -> FastAPI:
    return _app(db, storage, ["finances", "travelling"])


@pytest.fixture
def make_app(db: Session, storage: FakeStorage):  # type: ignore[no-untyped-def]
    return lambda modules: _app(db, storage, modules)
