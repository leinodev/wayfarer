from collections.abc import Iterator

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient
from sqlalchemy import Engine, delete
from sqlalchemy.orm import Session, sessionmaker

from app.core.config import Settings
from app.core.rate_limit import FailureLimiter, PgFailureLimiter
from app.main import create_app
from app.models import RateLimitHit
from tests.factories import TEST_PASSWORD, make_user


def login(client: TestClient, email: str, password: str) -> int:
    return client.post("/api/auth/login", json={"email": email, "password": password}).status_code


class TestLoginRateLimit:
    def test_locks_out_after_repeated_failures(self, client: TestClient, db: Session) -> None:
        user = make_user(db, email="target@example.com")
        assert all(login(client, user.email, "wrong-password-1") == 401 for _ in range(10))
        r = client.post("/api/auth/login", json={"email": user.email, "password": TEST_PASSWORD})
        assert r.status_code == 429
        assert r.json()["error"]["code"] == "rate_limited"
        assert int(r.headers["Retry-After"]) > 0

    def test_other_accounts_are_unaffected(self, client: TestClient, db: Session) -> None:
        make_user(db, email="target@example.com")
        other = make_user(db, email="other@example.com")
        for _ in range(10):
            login(client, "target@example.com", "wrong-password-1")
        assert login(client, other.email, TEST_PASSWORD) == 200

    def test_success_clears_earlier_failures(self, client: TestClient, db: Session) -> None:
        user = make_user(db, email="typo@example.com")
        for _ in range(9):
            login(client, user.email, "wrong-password-1")
        assert login(client, user.email, TEST_PASSWORD) == 200
        for _ in range(9):
            assert login(client, user.email, "wrong-password-1") == 401


def test_security_headers(client: TestClient) -> None:
    r = client.get("/api/health")
    assert r.headers["X-Content-Type-Options"] == "nosniff"
    assert r.headers["X-Frame-Options"] == "DENY"
    assert r.headers["Referrer-Policy"] == "strict-origin-when-cross-origin"
    assert "default-src 'none'" in r.headers["Content-Security-Policy"]


def test_docs_page_is_not_blocked_by_the_api_csp(client: TestClient) -> None:
    r = client.get("/docs")
    assert r.status_code == 200
    assert "Content-Security-Policy" not in r.headers


def test_oversized_bodies_are_rejected(auth_client: TestClient) -> None:
    r = auth_client.post(
        "/api/groups",
        content=b'{"name": "' + b"x" * 1_100_000 + b'"}',
        headers={"Content-Type": "application/json"},
    )
    assert r.status_code == 413
    assert r.json()["error"]["code"] == "payload_too_large"


class TestSharedLoginRateLimit:
    """The Postgres limiter commits on its own session: a failed login rolls its request
    transaction back, and the failure must still count, across app instances."""

    @pytest.fixture
    def pg_limiter(self, engine: Engine) -> Iterator[PgFailureLimiter]:
        factory = sessionmaker(engine, expire_on_commit=False)
        yield PgFailureLimiter(factory, "s" * 40)
        with factory() as s:
            s.execute(delete(RateLimitHit))
            s.commit()

    def test_failures_survive_the_rolled_back_request(
        self, app: FastAPI, client: TestClient, db: Session, pg_limiter: PgFailureLimiter
    ) -> None:
        app.state.login_limiter = pg_limiter
        user = make_user(db, email="target@example.com")
        assert all(login(client, user.email, "wrong-password-1") == 401 for _ in range(10))
        r = client.post("/api/auth/login", json={"email": user.email, "password": TEST_PASSWORD})
        assert r.status_code == 429
        assert int(r.headers["Retry-After"]) > 0

    def test_a_second_app_sees_the_lockout(
        self, app: FastAPI, client: TestClient, db: Session, pg_limiter: PgFailureLimiter
    ) -> None:
        app.state.login_limiter = pg_limiter
        user = make_user(db, email="target@example.com")
        for _ in range(10):
            login(client, user.email, "wrong-password-1")
        other = create_app()
        other.dependency_overrides = dict(app.dependency_overrides)
        other.state.login_limiter = PgFailureLimiter(pg_limiter.session_factory, "s" * 40)
        with TestClient(other) as second:
            assert login(second, user.email, TEST_PASSWORD) == 429


def test_create_app_uses_the_postgres_limiter_when_configured(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    from app import main

    settings = Settings(rate_limit_backend="postgres")
    monkeypatch.setattr(main, "get_settings", lambda: settings)
    assert isinstance(main.create_app().state.login_limiter, PgFailureLimiter)
    monkeypatch.setattr(main, "get_settings", lambda: Settings())
    assert isinstance(main.create_app().state.login_limiter, FailureLimiter)
