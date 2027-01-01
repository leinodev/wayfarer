from functools import lru_cache
from pathlib import Path
from typing import Literal

from pydantic import Field, model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

ROOT_ENV_FILE = Path(__file__).resolve().parents[3] / ".env"
DEV_JWT_SECRET = "dev-only-insecure-jwt-secret-change-me-0000"  # noqa: S105
DEV_S3_SECRET = "wayfarer-dev-secret"  # noqa: S105  (docker-compose RustFS)
DEV_RATE_LIMIT_SECRET = "dev-only-insecure-rate-limit-secret-0000"  # noqa: S105


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=ROOT_ENV_FILE, extra="ignore")

    app_env: Literal["dev", "test", "prod"] = "dev"
    database_url: str = "postgresql+psycopg://wayfarer:wayfarer@localhost:5432/wayfarer"
    test_database_url: str = "postgresql+psycopg://wayfarer:wayfarer@localhost:5432/wayfarer_test"
    jwt_secret: str = Field(default=DEV_JWT_SECRET, min_length=32)
    jwt_expire_days: int = Field(default=14, ge=1, le=90)
    cookie_secure: bool = False
    cors_origins: str = "http://localhost:5173"
    log_format: Literal["text", "json"] = "text"
    # Object storage (S3-compatible; RustFS in dev). The API talks to s3_endpoint_url; presigned
    # URLs are signed for s3_public_endpoint_url, which must be reachable from the browser.
    s3_endpoint_url: str = "http://localhost:9000"
    s3_public_endpoint_url: str = "http://localhost:9000"
    s3_region: str = "us-east-1"
    s3_bucket: str = "wayfarer"
    s3_access_key: str = "wayfarer"
    s3_secret_key: str = Field(default=DEV_S3_SECRET, min_length=8)
    max_upload_bytes: int = Field(default=25 * 1024 * 1024, ge=1)
    presign_ttl_seconds: int = Field(default=300, ge=30, le=3600)
    #: Comma-separated pluggable modules to enable (e.g. "finances"). Empty: core only.
    modules: str = ""
    #: Where the app is served, e.g. https://app.wayfarer.leino.dev (links in emails, later phases).
    public_base_url: str = "http://localhost:5173"
    #: AGPL section 13 source offer; "{version}" is replaced with app_version. Required in prod.
    source_url: str = ""
    #: Build revision, injected at image build time.
    app_version: str = "dev"
    #: "postgres" shares failed-login counts across API processes; required in prod.
    rate_limit_backend: Literal["memory", "postgres"] = "memory"
    #: HMAC key for rate-limit keys, so emails and IPs are never stored.
    rate_limit_secret: str = Field(default=DEV_RATE_LIMIT_SECRET, min_length=32)
    #: Self-hosted GlitchTip (Sentry-compatible) DSN. Empty: monitoring off.
    sentry_dsn: str = ""
    sentry_environment: str = "dev"
    sentry_traces_sample_rate: float = Field(default=0.0, ge=0, le=1)
    job_poll_seconds: float = Field(default=1.0, gt=0, le=60)
    job_max_attempts: int = Field(default=5, ge=1, le=20)
    #: "file" writes each email as JSON to email_outbox_dir (dev, E2E); "fake" keeps them in
    #: memory (tests); production requires "postmark".
    email_backend: Literal["file", "postmark", "fake"] = "file"
    email_outbox_dir: str = ".outbox"
    email_from: str = "Wayfarer <hello@localhost>"
    postmark_server_token: str = ""
    postmark_api_url: str = "https://api.postmarkapp.com"
    postmark_transactional_stream: str = "outbound"
    #: Reminders and reports (phase 5).
    postmark_broadcast_stream: str = "broadcasts"
    #: Web push (VAPID). Both keys empty: push is off. `python -m app.cli vapid-keys` makes a
    #: pair. The subject is a contact the push services can reach ("mailto:..." or a URL).
    vapid_public_key: str = ""
    vapid_private_key: str = ""
    vapid_subject: str = "mailto:hello@localhost"
    #: "webpush" sends for real; "file" writes JSON to <email_outbox_dir>/push (dev, E2E);
    #: "fake" keeps pushes in memory (tests).
    push_backend: Literal["webpush", "file", "fake"] = "webpush"
    #: A reminder whose time passed longer ago than this (worker down) is skipped for the day.
    reminder_catchup_minutes: int = Field(default=120, ge=5, le=720)
    #: Emailing endpoints (sign-up, reset, verify, email change) per hour.
    email_requests_per_address: int = Field(default=5, ge=1)
    email_requests_per_ip: int = Field(default=30, ge=1)
    #: Data exports: link lifetime, and one export per this many hours.
    export_ttl_hours: int = Field(default=24, ge=1)
    export_cooldown_hours: int = Field(default=24, ge=0)
    #: Imports: the uploaded ZIP, and limits checked before anything is read from it.
    import_max_bytes: int = Field(default=1 << 30, ge=1)
    import_max_entries: int = Field(default=100_000, ge=1)
    import_max_uncompressed_bytes: int = Field(default=4 << 30, ge=1)
    #: Days between asking to delete an account and the purge.
    deletion_grace_days: int = Field(default=7, ge=0)
    #: Inactive accounts: warn after these days without activity, delete after the last.
    retention_enabled: bool = False
    retention_warn_days: str = "365,700"
    retention_delete_days: int = Field(default=730, ge=1)
    #: Sign in with Google: enabled when google_client_id is set. Endpoints are settings so
    #: E2E can point them at a local fake provider.
    google_client_id: str = ""
    google_client_secret: str = ""
    google_authorize_url: str = "https://accounts.google.com/o/oauth2/v2/auth"
    google_token_url: str = "https://oauth2.googleapis.com/token"  # noqa: S105  (a URL)
    google_jwks_url: str = "https://www.googleapis.com/oauth2/v3/certs"
    google_issuer: str = "https://accounts.google.com"
    #: Sign in with Apple: enabled when apple_client_id (the Services ID) is set.
    apple_client_id: str = ""
    apple_team_id: str = ""
    apple_key_id: str = ""
    #: The .p8 key's PEM text (ES256); signs Apple's client secret.
    apple_private_key: str = ""
    apple_authorize_url: str = "https://appleid.apple.com/auth/authorize"
    apple_token_url: str = "https://appleid.apple.com/auth/token"  # noqa: S105  (a URL)
    apple_jwks_url: str = "https://appleid.apple.com/auth/keys"
    apple_issuer: str = "https://appleid.apple.com"

    #: Closed beta: new accounts need an invite code (`python -m app.cli invites create`).
    invite_only: bool = False
    #: Where "Send feedback" points (mailto: or a form URL); empty hides the link.
    feedback_url: str = ""
    #: Self-hosted Umami for the sign-up funnel (no cookies, aggregate only). Both empty: off.
    umami_script_url: str = ""
    umami_website_id: str = ""
    #: Billing (hosted Wayfarer only). "off": every account is unlimited and no billing UI or
    #: endpoint exists (self-hosting, CI). "stripe": trial, Free limits and Plus via Stripe.
    billing: Literal["off", "stripe"] = "off"
    billing_trial_days: int = Field(default=30, ge=0)
    plan_free_open_goals: int = Field(default=10, ge=1)
    plan_free_history_days: int = Field(default=30, ge=7)
    plan_free_storage_mb: int = Field(default=100, ge=1)
    #: Plus has no limits except fair use on file storage.
    plan_plus_storage_mb: int = Field(default=10240, ge=1)
    founder_seats: int = Field(default=300, ge=0)
    stripe_secret_key: str = ""
    stripe_webhook_secret: str = ""
    stripe_price_plus_monthly: str = ""
    stripe_price_plus_yearly: str = ""
    stripe_price_founder: str = ""
    #: A setting so E2E can point it at a local fake.
    stripe_api_base: str = "https://api.stripe.com"
    #: "http" talks to stripe_api_base; "fake" keeps everything in memory (tests).
    stripe_backend: Literal["http", "fake"] = "http"

    @model_validator(mode="after")
    def _refuse_dev_secret_in_prod(self) -> "Settings":
        if self.app_env != "prod":
            return self
        if self.jwt_secret == DEV_JWT_SECRET:
            raise ValueError("JWT_SECRET must be set when APP_ENV=prod")
        if self.s3_secret_key == DEV_S3_SECRET:
            raise ValueError("S3_SECRET_KEY must be set when APP_ENV=prod")
        if not self.cookie_secure:
            raise ValueError("COOKIE_SECURE must be true when APP_ENV=prod")
        if self.rate_limit_secret == DEV_RATE_LIMIT_SECRET:
            raise ValueError("RATE_LIMIT_SECRET must be set when APP_ENV=prod")
        if self.rate_limit_backend != "postgres":
            raise ValueError("RATE_LIMIT_BACKEND must be 'postgres' when APP_ENV=prod")
        if not self.source_url:
            raise ValueError("SOURCE_URL must be set when APP_ENV=prod (AGPL source offer)")
        if not self.public_base_url.startswith("https://"):
            raise ValueError("PUBLIC_BASE_URL must start with https:// when APP_ENV=prod")
        if self.email_backend != "postmark":
            raise ValueError("EMAIL_BACKEND must be 'postmark' when APP_ENV=prod")
        if not self.postmark_server_token:
            raise ValueError("POSTMARK_SERVER_TOKEN must be set when APP_ENV=prod")
        if self.billing == "stripe" and not (
            self.stripe_secret_key
            and self.stripe_webhook_secret
            and self.stripe_price_plus_monthly
            and self.stripe_price_plus_yearly
            and self.stripe_price_founder
        ):
            raise ValueError(
                "STRIPE_SECRET_KEY, STRIPE_WEBHOOK_SECRET and the three STRIPE_PRICE_* must be set "
                "when BILLING=stripe"
            )
        if self.google_client_id and not self.google_client_secret:
            raise ValueError("GOOGLE_CLIENT_SECRET must be set when GOOGLE_CLIENT_ID is")
        if self.apple_client_id and not (
            self.apple_team_id and self.apple_key_id and self.apple_private_key
        ):
            raise ValueError(
                "APPLE_TEAM_ID, APPLE_KEY_ID and APPLE_PRIVATE_KEY must be set with APPLE_CLIENT_ID"
            )
        return self

    @property
    def push_enabled(self) -> bool:
        return bool(self.vapid_public_key and self.vapid_private_key)

    @property
    def cors_origin_list(self) -> list[str]:
        return [o.strip() for o in self.cors_origins.split(",") if o.strip()]

    @property
    def source_url_for_version(self) -> str:
        return self.source_url.replace("{version}", self.app_version)

    @property
    def retention_warn_day_list(self) -> list[int]:
        return sorted(int(d) for d in self.retention_warn_days.split(",") if d.strip())

    @property
    def module_list(self) -> list[str]:
        return [m.strip() for m in self.modules.split(",") if m.strip()]


@lru_cache
def get_settings() -> Settings:
    return Settings()
