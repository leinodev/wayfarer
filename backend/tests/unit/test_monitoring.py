"""Error monitoring (self-hosted GlitchTip through sentry-sdk) never sends user text."""

import json
import logging
from typing import Any

import pytest
import sentry_sdk
from fastapi import FastAPI
from fastapi.testclient import TestClient
from sqlalchemy.exc import IntegrityError

from app.core import monitoring
from app.core.config import Settings
from app.core.monitoring import init_monitoring, scrub_breadcrumb, scrub_event

SECRET = "my secret goal title"
EMAIL = "someone@example.com"


def realistic_event() -> dict[str, Any]:
    return {
        "request": {
            "url": f"https://app.example.test/api/goals?q={SECRET}",
            "method": "POST",
            "query_string": f"q={SECRET}",
            "data": {"title": SECRET},
            "cookies": {"wayfarer_session": "jwt"},
            "headers": {
                "Cookie": "wayfarer_session=jwt",
                "User-Agent": "Mozilla/5.0",
                "X-Request-ID": "abc",
                "Authorization": "Bearer t",
            },
            "env": {"REMOTE_ADDR": "203.0.113.7"},
        },
        "user": {"id": "u-1", "email": EMAIL, "ip_address": "203.0.113.7"},
        "exception": {
            "values": [
                {
                    "type": "IntegrityError",
                    "module": "sqlalchemy.exc",
                    "value": f"Key (email)=({EMAIL}) already exists [parameters: {SECRET}]",
                    "stacktrace": {
                        "frames": [{"filename": "app/x.py", "lineno": 3, "vars": {"title": SECRET}}]
                    },
                }
            ]
        },
        "logentry": {"message": "unhandled_error", "params": [SECRET]},
        "extra": {"request_id": "abc", "job_id": "j-1", "kind": "ops.x", "title": SECRET},
        "breadcrumbs": {"values": [{"category": "query", "data": {"params": SECRET}}]},
    }


class TestScrubEvent:
    def test_removes_every_piece_of_user_text(self) -> None:
        scrubbed = scrub_event(realistic_event(), {})
        assert scrubbed is not None
        text = json.dumps(scrubbed)
        assert SECRET not in text
        assert EMAIL not in text
        assert "203.0.113.7" not in text
        assert "jwt" not in text and "Bearer" not in text

    def test_keeps_what_is_needed_to_debug(self) -> None:
        scrubbed = scrub_event(realistic_event(), {})
        assert scrubbed is not None
        assert scrubbed["user"] == {"id": "u-1"}
        assert scrubbed["request"]["url"] == "https://app.example.test/api/goals"
        assert scrubbed["request"]["method"] == "POST"
        assert scrubbed["request"]["headers"] == {
            "User-Agent": "Mozilla/5.0",
            "X-Request-ID": "abc",
        }
        [exc] = scrubbed["exception"]["values"]
        assert exc["type"] == "IntegrityError"
        assert exc["stacktrace"]["frames"][0]["lineno"] == 3
        assert "vars" not in exc["stacktrace"]["frames"][0]
        assert scrubbed["extra"] == {"request_id": "abc", "job_id": "j-1", "kind": "ops.x"}
        assert scrubbed["logentry"] == {"message": "unhandled_error"}

    def test_an_event_without_a_request_is_fine(self) -> None:
        assert scrub_event({"message": "x"}, {}) == {"message": "x"}


class TestScrubBreadcrumb:
    def test_http_breadcrumbs_keep_method_path_and_status(self) -> None:
        crumb = {
            "category": "httplib",
            "type": "http",
            "data": {
                "url": f"https://s3.example.test/key?X-Amz-Signature=s&name={SECRET}",
                "method": "PUT",
                "status_code": 200,
                "body": SECRET,
            },
        }
        assert scrub_breadcrumb(crumb, {}) == {
            "category": "httplib",
            "type": "http",
            "data": {"url": "https://s3.example.test/key", "method": "PUT", "status_code": 200},
        }

    def test_sql_breadcrumbs_lose_their_parameters(self) -> None:
        crumb = {"category": "query", "message": "SELECT 1", "data": {"params": SECRET}}
        assert scrub_breadcrumb(crumb, {}) == {"category": "query", "message": "SELECT 1"}

    def test_log_breadcrumbs_keep_only_allowed_extras(self) -> None:
        crumb = {
            "category": "wayfarer",
            "message": "login_failed",
            "data": {"user_id": "u-1", "detail": EMAIL},
        }
        assert scrub_breadcrumb(crumb, {}) == {
            "category": "wayfarer",
            "message": "login_failed",
            "data": {"user_id": "u-1"},
        }


class TestInit:
    def test_off_without_a_dsn(self, monkeypatch: pytest.MonkeyPatch) -> None:
        calls: list[dict[str, Any]] = []
        monkeypatch.setattr(sentry_sdk, "init", lambda **kw: calls.append(kw))
        assert init_monitoring(Settings(sentry_dsn="")) is False
        assert calls == []

    def test_on_with_a_dsn_and_collects_nothing_personal(
        self, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        calls: list[dict[str, Any]] = []
        monkeypatch.setattr(sentry_sdk, "init", lambda **kw: calls.append(kw))
        settings = Settings(
            sentry_dsn="https://key@glitchtip.example.test/1",
            sentry_environment="staging",
            app_version="abc123",
            sentry_traces_sample_rate=0.1,
        )
        assert init_monitoring(settings) is True
        [kw] = calls
        assert kw["dsn"] == "https://key@glitchtip.example.test/1"
        assert (kw["environment"], kw["release"]) == ("staging", "abc123")
        assert kw["traces_sample_rate"] == 0.1
        assert kw["max_request_body_size"] == "never"
        assert kw["before_send"] is scrub_event
        assert kw["before_breadcrumb"] is scrub_breadcrumb
        collect = kw["data_collection"]
        assert collect["user_info"] is False
        assert collect["stack_frame_variables"] is False
        assert collect["database_query_data"] is False
        assert collect["http_bodies"] == []
        assert collect["cookies"] == {"mode": "off"}
        assert collect["url_query_params"] == {"mode": "off"}
        assert collect["http_headers"]["request"]["mode"] == "allowlist"


def test_integrity_errors_are_logged_without_the_conflicting_values(
    app: FastAPI, caplog: pytest.LogCaptureFixture
) -> None:
    @app.get("/api/_dup")
    def dup() -> None:
        raise IntegrityError(
            "INSERT INTO users", {"email": EMAIL}, Exception(f"Key (email)=({EMAIL}) exists")
        )

    with caplog.at_level(logging.INFO):
        r = TestClient(app).get("/api/_dup")
    assert r.status_code == 409
    logged = [r for r in caplog.records if r.getMessage() == "integrity_error"]
    assert logged
    assert all(EMAIL not in json.dumps(r.__dict__, default=str) for r in logged)


def test_job_failures_are_reported_with_ids_only(monkeypatch: pytest.MonkeyPatch) -> None:
    captured: list[tuple[BaseException, dict[str, str]]] = []

    def fake_capture(exc: BaseException, tags: dict[str, str]) -> None:
        captured.append((exc, tags))

    monkeypatch.setattr(monitoring, "_capture_with_tags", fake_capture)
    err = ValueError(SECRET)
    monitoring.report_job_failure(err, job_id="j-1", kind="ops.x")
    assert captured == [(err, {"job_id": "j-1", "kind": "ops.x"})]
