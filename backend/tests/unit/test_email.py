"""Transactional email: senders, templates and the `email.send` job.

Subjects are fixed strings (no user content), HTML is escaped, and nothing but the template
name and the job id is logged.
"""

import json
from collections.abc import Iterator
from pathlib import Path

import httpx
import pytest
from sqlalchemy.orm import Session

from app.core import email
from app.core.email import (
    EmailMessage,
    EmailRejectedError,
    EmailTransportError,
    FakeSender,
    FileSender,
    PostmarkSender,
    send_email,
)
from app.emails.templates import TEMPLATES, render
from app.jobs import queue
from app.jobs.registry import core_handlers
from app.jobs.worker import run_job
from app.models import Job, JobStatus

MSG = EmailMessage(
    to="ada@example.com",
    subject="Reset your Wayfarer password",
    text="plain",
    html="<p>html</p>",
    stream="outbound",
    tag="reset",
)


@pytest.fixture
def fake_sender() -> Iterator[FakeSender]:
    sender = FakeSender()
    email.set_email_sender(sender)
    yield sender
    email.set_email_sender(None)


class TestPostmarkHeaders:
    def test_sends_extra_headers_for_one_click_unsubscribe(self) -> None:
        seen: list[httpx.Request] = []

        def handler(request: httpx.Request) -> httpx.Response:
            seen.append(request)
            return httpx.Response(200, json={"ErrorCode": 0})

        sender = PostmarkSender(
            "t",
            "https://postmark.test",
            sender="w@x.test",
            client=httpx.Client(transport=httpx.MockTransport(handler)),
        )
        msg = EmailMessage(
            to="a@b.test",
            subject="s",
            text="t",
            html="h",
            stream="broadcasts",
            tag="reminder",
            headers=(
                ("List-Unsubscribe", "<https://app.test/u>"),
                ("List-Unsubscribe-Post", "List-Unsubscribe=One-Click"),
            ),
        )
        sender.send(msg)
        assert json.loads(seen[0].content)["Headers"] == [
            {"Name": "List-Unsubscribe", "Value": "<https://app.test/u>"},
            {"Name": "List-Unsubscribe-Post", "Value": "List-Unsubscribe=One-Click"},
        ]


class TestPostmark:
    def _sender(self, handler: httpx.MockTransport) -> PostmarkSender:
        return PostmarkSender(
            "server-token",
            "https://postmark.test",
            sender="Wayfarer <hello@wayfarer.test>",
            client=httpx.Client(transport=handler),
        )

    def test_posts_the_message_to_the_email_endpoint(self) -> None:
        seen: list[httpx.Request] = []

        def handler(request: httpx.Request) -> httpx.Response:
            seen.append(request)
            return httpx.Response(200, json={"ErrorCode": 0, "MessageID": "m1"})

        self._sender(httpx.MockTransport(handler)).send(MSG)

        (request,) = seen
        assert request.url == "https://postmark.test/email"
        assert request.headers["X-Postmark-Server-Token"] == "server-token"
        assert request.headers["Accept"] == "application/json"
        assert json.loads(request.content) == {
            "From": "Wayfarer <hello@wayfarer.test>",
            "To": "ada@example.com",
            "Subject": "Reset your Wayfarer password",
            "TextBody": "plain",
            "HtmlBody": "<p>html</p>",
            "MessageStream": "outbound",
            "Tag": "reset",
        }

    def test_a_rejected_message_is_permanent(self) -> None:
        sender = self._sender(
            httpx.MockTransport(lambda r: httpx.Response(422, json={"ErrorCode": 300}))
        )
        with pytest.raises(EmailRejectedError):
            sender.send(MSG)

    @pytest.mark.parametrize("status", [429, 500, 503])
    def test_server_errors_are_retried(self, status: int) -> None:
        sender = self._sender(httpx.MockTransport(lambda r: httpx.Response(status)))
        with pytest.raises(EmailTransportError):
            sender.send(MSG)

    def test_network_failures_are_retried(self) -> None:
        def handler(request: httpx.Request) -> httpx.Response:
            raise httpx.ConnectError("refused", request=request)

        with pytest.raises(EmailTransportError):
            self._sender(httpx.MockTransport(handler)).send(MSG)


def test_file_sender_writes_one_json_file_per_message(tmp_path: Path) -> None:
    FileSender(tmp_path / "outbox").send(MSG)
    (path,) = list((tmp_path / "outbox").glob("*.json"))
    assert json.loads(path.read_text()) == {
        "to": "ada@example.com",
        "subject": "Reset your Wayfarer password",
        "text": "plain",
        "html": "<p>html</p>",
        "stream": "outbound",
        "tag": "reset",
        "headers": [],
    }


class TestTemplates:
    PARAMS = {
        "name": "<b>Ada</b>",
        "link": "https://app.test/reset-password#token=abc",
        "new_email": "new@example.com",
    }

    @pytest.mark.parametrize("template", sorted(TEMPLATES))
    def test_subjects_carry_no_user_content(self, template: str) -> None:
        rendered = render(template, self.PARAMS)
        assert "Ada" not in rendered.subject
        assert "example.com" not in rendered.subject
        assert rendered.subject.strip()

    @pytest.mark.parametrize("template", sorted(TEMPLATES))
    def test_html_escapes_parameters(self, template: str) -> None:
        rendered = render(template, self.PARAMS)
        assert "<b>Ada</b>" not in rendered.html

    def test_links_appear_in_both_parts(self) -> None:
        rendered = render("reset", self.PARAMS)
        assert self.PARAMS["link"] in rendered.text
        assert self.PARAMS["link"] in rendered.html

    def test_reminders_list_their_lines_and_offer_a_way_out(self) -> None:
        rendered = render(
            "reminder",
            {
                "heading": "2 habits due today",
                "intro": "Two habits are still open today.",
                "lines": "Stretch <daily>\nRead",
                "link": "https://app.test/today",
                "settings_link": "https://app.test/settings",
                "unsubscribe_link": "https://app.test/unsubscribe#token=t",
            },
        )
        assert rendered.subject == "2 habits due today"
        assert "<li>Stretch &lt;daily&gt;</li><li>Read</li>" in rendered.html
        assert "- Stretch <daily>" in rendered.text
        for link in ("https://app.test/settings", "https://app.test/unsubscribe#token=t"):
            assert link in rendered.text
            assert link in rendered.html

    def test_unknown_template_raises(self) -> None:
        with pytest.raises(KeyError):
            render("nope", {})


class TestSendJob:
    def test_send_email_enqueues_one_job(self, db: Session) -> None:
        job_id = send_email(db, "ada@example.com", "reset", {"name": "K", "link": "L"})
        job = db.get(Job, job_id)
        assert job is not None
        assert job.kind == "email.send"
        assert job.payload == {
            "to": "ada@example.com",
            "template": "reset",
            "params": {"name": "K", "link": "L"},
        }

    def test_the_job_sends_and_then_forgets_the_payload(
        self, db: Session, fake_sender: FakeSender, caplog: pytest.LogCaptureFixture
    ) -> None:
        send_email(db, "ada@example.com", "reset", {"name": "Ada", "link": "https://l.test/x"})
        (job,) = queue.claim(db, 1)
        with caplog.at_level("INFO"):
            assert run_job(db, job, core_handlers(), max_attempts=3)

        (sent,) = fake_sender.sent
        assert sent.to == "ada@example.com"
        assert sent.tag == "reset"
        assert sent.stream == "outbound"
        assert "https://l.test/x" in sent.text
        assert job.status == JobStatus.DONE
        assert job.payload == {}
        logged = " ".join(f"{r.getMessage()} {r.__dict__}" for r in caplog.records)
        assert "ada@example.com" not in logged
        assert "https://l.test/x" not in logged

    def test_a_rejected_message_is_not_retried(self, db: Session) -> None:
        class Rejecting:
            def send(self, msg: EmailMessage) -> None:
                raise EmailRejectedError("rejected")

        email.set_email_sender(Rejecting())
        try:
            send_email(db, "bad@example.com", "reset", {"name": "K", "link": "L"})
            (job,) = queue.claim(db, 1)
            run_job(db, job, core_handlers(), max_attempts=3)
        finally:
            email.set_email_sender(None)
        assert job.status == JobStatus.DONE
        assert job.payload == {}

    def test_a_transport_failure_retries(self, db: Session) -> None:
        class Failing:
            def send(self, msg: EmailMessage) -> None:
                raise EmailTransportError("down")

        email.set_email_sender(Failing())
        try:
            send_email(db, "ada@example.com", "reset", {"name": "K", "link": "L"})
            (job,) = queue.claim(db, 1)
            run_job(db, job, core_handlers(), max_attempts=3)
        finally:
            email.set_email_sender(None)
        assert job.status == JobStatus.QUEUED
        assert job.last_error_type == "EmailTransportError"


def test_settings_pick_the_sender(tmp_path: Path) -> None:
    from app.core.config import Settings

    assert isinstance(email.sender_from_settings(Settings(email_backend="fake")), FakeSender)
    file_sender = email.sender_from_settings(
        Settings(email_backend="file", email_outbox_dir=str(tmp_path))
    )
    assert isinstance(file_sender, FileSender)
    postmark = email.sender_from_settings(
        Settings(email_backend="postmark", postmark_server_token="t")
    )
    assert isinstance(postmark, PostmarkSender)


def test_postmark_removes_an_address_from_both_streams() -> None:
    seen: list[httpx.Request] = []

    def handler(request: httpx.Request) -> httpx.Response:
        seen.append(request)
        return httpx.Response(200, json={"Suppressions": []})

    sender = PostmarkSender(
        "server-token",
        "https://postmark.test",
        sender="Wayfarer <hello@wayfarer.test>",
        client=httpx.Client(transport=httpx.MockTransport(handler)),
    )
    sender.remove_suppression("Gone@Example.com", ["outbound", "broadcasts"])
    assert [r.url.path for r in seen] == [
        "/message-streams/outbound/suppressions/delete",
        "/message-streams/broadcasts/suppressions/delete",
    ]
    assert json.loads(seen[0].content) == {"Suppressions": [{"EmailAddress": "Gone@Example.com"}]}
    assert seen[0].headers["X-Postmark-Server-Token"] == "server-token"


def test_fake_and_file_senders_have_nothing_to_unsuppress(tmp_path: Path) -> None:
    fake = FakeSender()
    fake.remove_suppression("a@example.com", ["outbound"])
    assert fake.unsuppressed == ["a@example.com"]
    FileSender(tmp_path).remove_suppression("a@example.com", ["outbound"])
