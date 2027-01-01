"""Web push (VAPID). Backends: pywebpush (production), JSON files (dev, E2E), memory (tests).

Payloads carry only counts and fixed text: they show on lock screens. Never log endpoints,
which identify a browser; log statuses only.
"""

import json
import logging
import uuid
from dataclasses import asdict, dataclass, field
from datetime import UTC, datetime
from pathlib import Path
from typing import Protocol

from app.core.config import Settings, get_settings

logger = logging.getLogger(__name__)

TTL_SECONDS = 12 * 60 * 60  # a reminder older than half a day is noise


@dataclass(frozen=True)
class PushMessage:
    title: str
    body: str
    #: Path inside the app to open when the notification is tapped.
    url: str
    #: Replaces an earlier notification with the same tag instead of stacking.
    tag: str


@dataclass(frozen=True)
class PushTarget:
    endpoint: str
    p256dh: str
    auth: str


class PushGoneError(Exception):
    """The push service says the subscription no longer exists (404/410): forget it."""


class PushTransportError(Exception):
    """The push service failed or couldn't be reached; the subscription is kept."""


class PushSender(Protocol):
    def send(self, target: PushTarget, msg: PushMessage) -> None: ...


class WebPushSender:
    def __init__(self, private_key: str, subject: str):
        self.private_key = private_key
        self.subject = subject

    def send(self, target: PushTarget, msg: PushMessage) -> None:
        from pywebpush import WebPushException, webpush

        info = {"endpoint": target.endpoint, "keys": {"p256dh": target.p256dh, "auth": target.auth}}
        try:
            webpush(
                info,
                data=json.dumps(asdict(msg)),
                vapid_private_key=self.private_key,
                vapid_claims={"sub": self.subject},
                ttl=TTL_SECONDS,
                timeout=10,
            )
        except WebPushException as exc:
            status = exc.response.status_code if exc.response is not None else None
            if status in (404, 410):
                raise PushGoneError(str(status)) from exc
            raise PushTransportError(f"push_status={status}") from exc


class FilePushSender:
    def __init__(self, directory: Path | str):
        self.directory = Path(directory)

    def send(self, target: PushTarget, msg: PushMessage) -> None:
        self.directory.mkdir(parents=True, exist_ok=True)
        stamp = datetime.now(UTC).strftime("%Y%m%dT%H%M%S%f")
        path = self.directory / f"{stamp}-{uuid.uuid4().hex[:8]}.json"
        tmp = path.with_suffix(".tmp")
        tmp.write_text(json.dumps({"endpoint": target.endpoint, **asdict(msg)}, indent=2))
        tmp.rename(path)


@dataclass
class FakePushSender:
    #: (endpoint, message) pairs, in sending order.
    sent: list[tuple[str, PushMessage]] = field(default_factory=list)
    #: Endpoints that answer "gone".
    gone: set[str] = field(default_factory=set)

    def send(self, target: PushTarget, msg: PushMessage) -> None:
        if target.endpoint in self.gone:
            raise PushGoneError("410")
        self.sent.append((target.endpoint, msg))


def sender_from_settings(settings: Settings) -> PushSender:
    if settings.push_backend == "fake":
        return FakePushSender()
    if settings.push_backend == "file":
        return FilePushSender(Path(settings.email_outbox_dir) / "push")
    return WebPushSender(settings.vapid_private_key, settings.vapid_subject)


_sender: PushSender | None = None


def get_push_sender() -> PushSender:
    global _sender
    if _sender is None:
        _sender = sender_from_settings(get_settings())
    return _sender


def set_push_sender(sender: PushSender | None) -> None:
    """Replace the sender (tests); None goes back to the configured one."""
    global _sender
    _sender = sender
