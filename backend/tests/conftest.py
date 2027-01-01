from collections.abc import Iterator

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient
from sqlalchemy import Engine, create_engine
from sqlalchemy.orm import Session

import app.models  # noqa: F401  (register every table on Base.metadata)
from app.api.deps import get_db
from app.core.config import get_settings
from app.core.email import FakeSender, set_email_sender
from app.core.push import FakePushSender, set_push_sender
from app.core.storage import get_storage
from app.db.base import Base
from app.main import create_app
from app.models import User
from tests.factories import TEST_PASSWORD, make_user
from tests.fakes import FakeStorage


@pytest.fixture(scope="session")
def engine() -> Iterator[Engine]:
    eng = create_engine(get_settings().test_database_url)
    Base.metadata.drop_all(eng)
    Base.metadata.create_all(eng)
    yield eng
    eng.dispose()


@pytest.fixture
def db(engine: Engine) -> Iterator[Session]:
    """A session whose work is rolled back after each test (commits become savepoints)."""
    with engine.connect() as conn:
        outer = conn.begin()
        session = Session(
            bind=conn, join_transaction_mode="create_savepoint", expire_on_commit=False
        )
        try:
            yield session
        finally:
            session.close()
            outer.rollback()


@pytest.fixture(autouse=True)
def outbox() -> Iterator[FakeSender]:
    """Every test sends email into memory; never to disk or the network."""
    sender = FakeSender()
    set_email_sender(sender)
    yield sender
    set_email_sender(None)


@pytest.fixture(autouse=True)
def pushes() -> Iterator[FakePushSender]:
    """Web push goes into memory too; never to a browser vendor's push service."""
    sender = FakePushSender()
    set_push_sender(sender)
    yield sender
    set_push_sender(None)


@pytest.fixture
def storage() -> FakeStorage:
    return FakeStorage()


@pytest.fixture
def app(db: Session, storage: FakeStorage) -> FastAPI:
    application = create_app(modules=[])  # core alone; tests/cross turns modules on
    application.dependency_overrides[get_storage] = lambda: storage

    def _test_db() -> Iterator[Session]:
        # Each request gets its own savepoint so a failed request rolls back only
        # its own work, never the data the test arranged beforehand.
        request_tx = db.begin_nested()
        try:
            yield db
            request_tx.commit()
        except Exception:
            request_tx.rollback()
            raise

    application.dependency_overrides[get_db] = _test_db
    return application


@pytest.fixture
def client(app: FastAPI) -> Iterator[TestClient]:
    with TestClient(app) as c:
        yield c


@pytest.fixture
def user(db: Session) -> User:
    return make_user(db)


@pytest.fixture
def other_user(db: Session) -> User:
    return make_user(db)


@pytest.fixture
def auth_client(client: TestClient, user: User) -> TestClient:
    r = client.post("/api/auth/login", json={"email": user.email, "password": TEST_PASSWORD})
    assert r.status_code == 200, r.text
    return client
