from typing import Any

import pytest
from pydantic import ValidationError

from app.core.config import DEV_JWT_SECRET, DEV_RATE_LIMIT_SECRET, Settings


def prod(**overrides: Any) -> Settings:
    """Production settings with every required value set; override one to test a refusal."""
    values: dict[str, Any] = {
        "app_env": "prod",
        "jwt_secret": "x" * 48,
        "s3_secret_key": "real-s3-secret",
        "cookie_secure": True,
        "rate_limit_backend": "postgres",
        "rate_limit_secret": "r" * 48,
        "source_url": "https://example.test/wayfarer",
        "public_base_url": "https://app.example.test",
        "email_backend": "postmark",
        "postmark_server_token": "pm-token",
    }
    return Settings(**(values | overrides))


def test_production_refuses_the_development_secret() -> None:
    with pytest.raises(ValidationError, match="JWT_SECRET must be set"):
        prod(jwt_secret=DEV_JWT_SECRET)


def test_production_accepts_a_real_secret() -> None:
    assert prod().app_env == "prod"


def test_secret_must_be_long_enough() -> None:
    with pytest.raises(ValidationError):
        Settings(jwt_secret="too-short")


def test_cors_origins_are_split() -> None:
    settings = Settings(cors_origins="http://a.test, http://b.test")
    assert settings.cors_origin_list == ["http://a.test", "http://b.test"]


def test_production_refuses_insecure_cookies() -> None:
    with pytest.raises(ValidationError, match="COOKIE_SECURE"):
        prod(cookie_secure=False)


def test_production_refuses_the_development_rate_limit_secret() -> None:
    with pytest.raises(ValidationError, match="RATE_LIMIT_SECRET"):
        prod(rate_limit_secret=DEV_RATE_LIMIT_SECRET)


def test_production_refuses_the_in_memory_limiter() -> None:
    with pytest.raises(ValidationError, match="RATE_LIMIT_BACKEND"):
        prod(rate_limit_backend="memory")


def test_production_refuses_an_empty_source_url() -> None:
    with pytest.raises(ValidationError, match="SOURCE_URL"):
        prod(source_url="")


def test_production_refuses_a_plain_http_base_url() -> None:
    with pytest.raises(ValidationError, match="PUBLIC_BASE_URL"):
        prod(public_base_url="http://app.example.test")


def test_development_defaults_need_nothing_external() -> None:
    settings = Settings(app_env="dev")
    assert settings.rate_limit_backend == "memory"
    assert settings.sentry_dsn == ""
    assert settings.source_url == ""
    assert settings.app_version == "dev"


@pytest.mark.parametrize(
    ("field", "value"),
    [
        ("sentry_traces_sample_rate", 1.5),
        ("job_poll_seconds", 0),
        ("job_max_attempts", 0),
        ("rate_limit_secret", "short"),
    ],
)
def test_out_of_range_values_are_refused(field: str, value: Any) -> None:
    with pytest.raises(ValidationError):
        Settings(**{field: value})


def test_source_url_expands_the_running_version() -> None:
    settings = Settings(source_url="https://example.test/tree/{version}", app_version="abc123")
    assert settings.source_url_for_version == "https://example.test/tree/abc123"


@pytest.mark.parametrize("backend", ["file", "fake"])
def test_production_sends_email_through_postmark(backend: str) -> None:
    with pytest.raises(ValidationError, match="EMAIL_BACKEND must be 'postmark'"):
        prod(email_backend=backend)


def test_production_needs_a_postmark_token() -> None:
    with pytest.raises(ValidationError, match="POSTMARK_SERVER_TOKEN must be set"):
        prod(postmark_server_token="")


def test_data_rights_defaults() -> None:
    s = Settings()
    assert s.export_ttl_hours == 24
    assert s.export_cooldown_hours == 24
    assert s.import_max_bytes == 1 << 30
    assert s.deletion_grace_days == 7
    assert s.retention_enabled is False
    assert s.retention_warn_day_list == [365, 700]
    assert s.retention_delete_days == 730
