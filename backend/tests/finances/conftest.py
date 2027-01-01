"""Finance tests run against an app with the module switched on and its own tables created."""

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
from tests.fakes import FakeStorage


@pytest.fixture(scope="session", autouse=True)
def finance_tables(engine: Engine) -> Iterator[None]:
    # The module's tables live on their own metadata, so the core fixture never creates them.
    FinBase.metadata.drop_all(engine)
    FinBase.metadata.create_all(engine)
    yield


@pytest.fixture
def app(db: Session, storage: FakeStorage) -> FastAPI:
    application = create_app(modules=["finances"])
    application.dependency_overrides[get_storage] = lambda: storage
    # No request may leave the machine; tests that need rates seed fin_fx_rates themselves.
    application.dependency_overrides[get_fx_provider] = lambda: None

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
