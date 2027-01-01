"""Transactional email.

Callers use `send_email`, which only enqueues an `email.send` job; the worker renders and
sends it. Backends: Postmark (production), a JSON file per message (dev and E2E), and an
in-memory fake (tests). Never log addresses, subjects or parameters.
"""

import json
import logging
import uuid
from collections.abc import Mapping, Sequence
from dataclasses import asdict, dataclass, field
from datetime import UTC, datetime
from pathlib import Path
from typing import Any, Protocol

import httpx
from sqlalchemy.orm import Session

from app.core.config import Settings, get_settings
from app.emails.templates import render
from app.jobs import queue

logger = logging.getLogger(__name__)

SEND_KIND = "email.send"


@dataclass(frozen=True)
class EmailMessage:
    to: str
    subject: str
    text: str
    html: str
    stream: str
    tag: str
    #: Extra headers, e.g. List-Unsubscribe on reminders.
    headers: tuple[tuple[str, str], ...] = ()


class EmailSender(Protocol):
    def send(self, msg: EmailMessage) -> None: ...

    #: Forget an address the provider stopped sending to (bounces, complaints): erasure.
    def remove_suppression(self, address: str, streams: Sequence[str]) -> None: ...


class EmailRejectedError(Exception):
    """The provider refused the message for good (bad address, inactive recipient)."""


class EmailTransportError(Exception):
    """The provider could not be reached or failed; the job retries with backoff."""


class PostmarkSender:
    def __init__(
        self,
        token: str,
        api_url: str,
        *,
        sender: str,
        client: httpx.Client | None = None,
    ):
        self.token = token
        self.base = api_url.rstrip("/")
        self.url = self.base + "/email"
        self.sender = sender
        self.client = client or httpx.Client(timeout=10)

    def send(self, msg: EmailMessage) -> None:
        body: dict[str, Any] = {
            "From": self.sender,
            "To": msg.to,
            "Subject": msg.subject,
            "TextBody": msg.text,
            "HtmlBody": msg.html,
            "MessageStream": msg.stream,
            "Tag": msg.tag,
        }
        if msg.headers:
            body["Headers"] = [{"Name": name, "Value": value} for name, value in msg.headers]
        headers = {"X-Postmark-Server-Token": self.token, "Accept": "application/json"}
        try:
            response = self.client.post(self.url, json=body, headers=headers)
        except httpx.HTTPError as exc:
            raise EmailTransportError(type(exc).__name__) from exc
        if response.status_code == 422:
            raise EmailRejectedError(f"postmark_rejected status={response.status_code}")
        if response.status_code >= 300:
            raise EmailTransportError(f"postmark_status={response.status_code}")

    def remove_suppression(self, address: str, streams: Sequence[str]) -> None:
        headers = {"X-Postmark-Server-Token": self.token, "Accept": "application/json"}
        body = {"Suppressions": [{"EmailAddress": address}]}
        for stream in streams:
            url = f"{self.base}/message-streams/{stream}/suppressions/delete"
            try:
                response = self.client.post(url, json=body, headers=headers)
            except httpx.HTTPError as exc:
                raise EmailTransportError(type(exc).__name__) from exc
            if response.status_code >= 300:
                raise EmailTransportError(f"postmark_status={response.status_code}")


class FileSender:
    def __init__(self, directory: Path | str):
        self.directory = Path(directory)

    def send(self, msg: EmailMessage) -> None:
        self.directory.mkdir(parents=True, exist_ok=True)
        stamp = datetime.now(UTC).strftime("%Y%m%dT%H%M%S%f")
        path = self.directory / f"{stamp}-{uuid.uuid4().hex[:8]}.json"
        tmp = path.with_suffix(".tmp")
        tmp.write_text(json.dumps(asdict(msg), indent=2))
        tmp.rename(path)  # readers never see a half-written file

    def remove_suppression(self, address: str, streams: Sequence[str]) -> None:
        """Nothing is ever suppressed on disk."""


@dataclass
class FakeSender:
    sent: list[EmailMessage] = field(default_factory=list)

    unsuppressed: list[str] = field(default_factory=list)

    def send(self, msg: EmailMessage) -> None:
        self.sent.append(msg)

    def remove_suppression(self, address: str, streams: Sequence[str]) -> None:
        self.unsuppressed.append(address)


def sender_from_settings(settings: Settings) -> EmailSender:
    if settings.email_backend == "postmark":
        return PostmarkSender(
            settings.postmark_server_token,
            settings.postmark_api_url,
            sender=settings.email_from,
        )
    if settings.email_backend == "fake":
        return FakeSender()
    return FileSender(settings.email_outbox_dir)


_sender: EmailSender | None = None


def get_email_sender() -> EmailSender:
    global _sender
    if _sender is None:
        _sender = sender_from_settings(get_settings())
    return _sender


def set_email_sender(sender: EmailSender | None) -> None:
    """Replace the sender (tests); None goes back to the configured one."""
    global _sender
    _sender = sender


def send_email(db: Session, to: str, template: str, params: Mapping[str, str]) -> uuid.UUID:
    """Queue one transactional email. The worker renders and sends it."""
    job_id = queue.enqueue(db, SEND_KIND, {"to": to, "template": template, "params": dict(params)})
    if job_id is None:  # cannot happen: no dedupe key, so the insert always succeeds
        raise RuntimeError("email job was not queued")
    return job_id


def send_broadcast(
    db: Session,
    to: str,
    template: str,
    params: Mapping[str, str],
    headers: Sequence[tuple[str, str]] = (),
) -> uuid.UUID:
    """Queue one reminder or report: the broadcast stream, kept apart from account email."""
    payload = {
        "to": to,
        "template": template,
        "params": dict(params),
        "stream": "broadcast",
        "headers": [list(h) for h in headers],
    }
    job_id = queue.enqueue(db, SEND_KIND, payload)
    if job_id is None:  # cannot happen: no dedupe key
        raise RuntimeError("email job was not queued")
    return job_id


def deliver(db: Session, payload: Mapping[str, Any]) -> None:
    """The `email.send` handler. An empty payload (already sent and forgotten) is a no-op."""
    if not payload:
        return
    settings = get_settings()
    template = str(payload["template"])
    rendered = render(template, payload.get("params") or {})
    msg = EmailMessage(
        to=str(payload["to"]),
        subject=rendered.subject,
        text=rendered.text,
        html=rendered.html,
        stream=(
            settings.postmark_broadcast_stream
            if payload.get("stream") == "broadcast"
            else settings.postmark_transactional_stream
        ),
        tag=template,
        headers=tuple((str(n), str(v)) for n, v in payload.get("headers") or ()),
    )
    try:
        get_email_sender().send(msg)
    except EmailRejectedError:
        logger.warning("email_rejected", extra={"template": template})
        return
    logger.info("email_sent", extra={"template": template})
