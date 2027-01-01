"""Push senders: pywebpush errors mapped to gone/transport, the file backend, and settings."""

import json
from pathlib import Path
from typing import Any

import pytest
import pywebpush

from app.core.config import Settings
from app.core.push import (
    FakePushSender,
    FilePushSender,
    PushGoneError,
    PushMessage,
    PushTarget,
    PushTransportError,
    WebPushSender,
    sender_from_settings,
)

TARGET = PushTarget("https://push.example/a", "p256dh", "auth")
MSG = PushMessage("1 habit due today", "Tap to log it.", "/today", "habits")


class _Response:
    def __init__(self, status_code: int):
        self.status_code = status_code


def _failing(status: int | None):  # type: ignore[no-untyped-def]
    def webpush(*args: Any, **kwargs: Any) -> None:
        response = _Response(status) if status is not None else None
        raise pywebpush.WebPushException("push failed", response=response)

    return webpush


def test_webpush_sends_the_message_as_json_with_vapid_claims(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    seen: dict[str, Any] = {}

    def webpush(info: dict[str, Any], **kwargs: Any) -> None:
        seen.update(info=info, **kwargs)

    monkeypatch.setattr(pywebpush, "webpush", webpush)
    WebPushSender("private", "mailto:ops@example.com").send(TARGET, MSG)
    assert seen["info"] == {
        "endpoint": TARGET.endpoint,
        "keys": {"p256dh": "p256dh", "auth": "auth"},
    }
    assert json.loads(seen["data"]) == {
        "title": MSG.title,
        "body": MSG.body,
        "url": "/today",
        "tag": "habits",
    }
    assert seen["vapid_claims"] == {"sub": "mailto:ops@example.com"}
    assert seen["ttl"] > 0


@pytest.mark.parametrize("status", [404, 410])
def test_webpush_gone_subscriptions(monkeypatch: pytest.MonkeyPatch, status: int) -> None:
    monkeypatch.setattr(pywebpush, "webpush", _failing(status))
    with pytest.raises(PushGoneError):
        WebPushSender("private", "mailto:x@example.com").send(TARGET, MSG)


@pytest.mark.parametrize("status", [500, 429, None])
def test_webpush_other_failures_keep_the_subscription(
    monkeypatch: pytest.MonkeyPatch, status: int | None
) -> None:
    monkeypatch.setattr(pywebpush, "webpush", _failing(status))
    with pytest.raises(PushTransportError):
        WebPushSender("private", "mailto:x@example.com").send(TARGET, MSG)


def test_file_sender_writes_one_json_file_per_push(tmp_path: Path) -> None:
    FilePushSender(tmp_path / "push").send(TARGET, MSG)
    [path] = (tmp_path / "push").glob("*.json")
    assert json.loads(path.read_text()) == {
        "endpoint": TARGET.endpoint,
        "title": MSG.title,
        "body": MSG.body,
        "url": "/today",
        "tag": "habits",
    }


def test_settings_pick_the_sender(tmp_path: Path) -> None:
    assert isinstance(sender_from_settings(Settings(push_backend="fake")), FakePushSender)
    file_sender = sender_from_settings(
        Settings(push_backend="file", email_outbox_dir=str(tmp_path))
    )
    assert isinstance(file_sender, FilePushSender)
    assert file_sender.directory == tmp_path / "push"
    assert isinstance(sender_from_settings(Settings(push_backend="webpush")), WebPushSender)
