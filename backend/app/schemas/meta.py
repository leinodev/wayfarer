from datetime import datetime

from pydantic import BaseModel

from app.schemas.common import OUT_CONFIG


class ReadyOut(BaseModel):
    model_config = OUT_CONFIG

    status: str
    #: When a background worker last finished its heartbeat job; None if never.
    worker_last_seen: datetime | None


class MetaOut(BaseModel):
    """Server facts the web app shows: the running version and the AGPL source offer."""

    model_config = OUT_CONFIG

    version: str
    #: Empty when the server has none configured (development); the link is then hidden.
    source_url: str
    #: Enabled "Continue with ..." providers, e.g. ["google", "apple"].
    sign_in_providers: list[str]
    #: VAPID public key for web push subscriptions; None when push is off on this server.
    push_public_key: str | None = None
    #: Closed beta: sign-up needs an invite code.
    invite_only: bool = False
    #: "Send feedback" target (mailto: or a URL); None hides the link.
    feedback_url: str | None = None
    #: Self-hosted Umami for the sign-up funnel; None: no analytics.
    analytics: "AnalyticsOut | None" = None


class AnalyticsOut(BaseModel):
    model_config = OUT_CONFIG

    script_url: str
    website_id: str
