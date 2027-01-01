from collections.abc import Iterator
from datetime import UTC, datetime
from typing import Any

from fastapi import FastAPI
from fastapi.testclient import TestClient
from pydantic import BaseModel
from sqlalchemy.exc import OperationalError
from sqlalchemy.orm import Session

from app.api.deps import get_db
from app.core.config import Settings, get_settings
from app.core.errors import ConflictError, NotFoundError
from app.jobs import queue


def test_health_returns_ok(client: TestClient) -> None:
    r = client.get("/api/health")
    assert r.status_code == 200
    assert r.json() == {"status": "ok"}


def test_response_carries_request_id(client: TestClient) -> None:
    r = client.get("/api/health")
    assert len(r.headers["X-Request-ID"]) == 32


def test_unknown_route_uses_error_envelope(client: TestClient) -> None:
    r = client.get("/api/does-not-exist")
    assert r.status_code == 404
    assert r.json()["error"]["code"] == "not_found"


def test_app_error_uses_error_envelope(app: FastAPI) -> None:
    @app.get("/api/_boom")
    def boom() -> None:
        raise NotFoundError("Goal not found", details={"id": "x"})

    r = TestClient(app).get("/api/_boom")
    assert r.status_code == 404
    assert r.json() == {
        "error": {"code": "not_found", "message": "Goal not found", "details": {"id": "x"}}
    }


def test_conflict_error_maps_to_409(app: FastAPI) -> None:
    @app.get("/api/_conflict")
    def conflict() -> None:
        raise ConflictError("Already exists")

    r = TestClient(app).get("/api/_conflict")
    assert r.status_code == 409
    assert r.json()["error"]["code"] == "conflict"


def test_request_validation_uses_error_envelope(app: FastAPI) -> None:
    class Payload(BaseModel):
        n: int

    @app.post("/api/_validate")
    def validate(payload: Payload) -> Payload:
        return payload

    r = TestClient(app).post("/api/_validate", json={"n": "not-a-number"})
    assert r.status_code == 422
    body = r.json()["error"]
    assert body["code"] == "validation_error"
    assert body["details"][0]["loc"] == ["body", "n"]


def test_unhandled_exception_returns_generic_500(app: FastAPI) -> None:
    @app.get("/api/_crash")
    def crash() -> None:
        raise RuntimeError("secret internals")

    r = TestClient(app, raise_server_exceptions=False).get("/api/_crash")
    assert r.status_code == 500
    assert r.json()["error"] == {
        "code": "internal_error",
        "message": "Internal server error",
        "details": None,
    }


class TestReadiness:
    def test_ready_when_the_database_answers(self, client: TestClient) -> None:
        r = client.get("/api/health/ready")
        assert r.status_code == 200
        assert r.json() == {"status": "ok", "worker_last_seen": None}

    def test_reports_when_the_worker_last_beat(self, client: TestClient, db: Session) -> None:
        at = datetime(2026, 6, 1, 12, 0, tzinfo=UTC)
        job_id = queue.enqueue(db, queue.HEARTBEAT, {}, now=at)
        [job] = queue.claim(db, limit=1, now=at)
        assert job.id == job_id
        queue.complete(job, now=at)
        db.flush()
        seen = client.get("/api/health/ready").json()["worker_last_seen"]
        assert datetime.fromisoformat(seen) == at

    def test_unavailable_when_the_database_fails(self, app: FastAPI) -> None:
        class BrokenSession:
            def execute(self, *args: Any, **kwargs: Any) -> None:
                raise OperationalError("SELECT 1", {}, Exception("connection refused"))

        def broken_db() -> Iterator[Any]:
            yield BrokenSession()

        app.dependency_overrides[get_db] = broken_db
        r = TestClient(app).get("/api/health/ready")
        assert r.status_code == 503
        assert r.json()["error"]["code"] == "unavailable"
        assert "refused" not in r.text


class TestMeta:
    def test_meta_is_public_and_expands_the_version(self, app: FastAPI) -> None:
        settings = Settings(source_url="https://example.test/tree/{version}", app_version="abc123")
        app.dependency_overrides[get_settings] = lambda: settings
        r = TestClient(app).get("/api/meta")
        assert r.status_code == 200
        assert r.json() == {
            "version": "abc123",
            "source_url": "https://example.test/tree/abc123",
            "sign_in_providers": [],
            "push_public_key": None,
            "invite_only": False,
            "feedback_url": None,
            "analytics": None,
        }

    def test_meta_offers_the_push_key_when_push_is_configured(self, app: FastAPI) -> None:
        settings = Settings(vapid_public_key="BPub", vapid_private_key="priv")
        app.dependency_overrides[get_settings] = lambda: settings
        assert TestClient(app).get("/api/meta").json()["push_public_key"] == "BPub"

    def test_meta_has_an_empty_source_url_in_development(self, client: TestClient) -> None:
        body = client.get("/api/meta").json()
        assert set(body) == {
            "version",
            "source_url",
            "sign_in_providers",
            "push_public_key",
            "invite_only",
            "feedback_url",
            "analytics",
        }
