"""Helpers for asserting on queued emails (send_email only enqueues `email.send` jobs)."""

from typing import Any

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models import Job, JobStatus


def queued_emails(db: Session) -> list[dict[str, Any]]:
    """Payloads of queued email jobs, oldest first: {"to", "template", "params"}."""
    jobs = db.scalars(
        select(Job)
        .where(Job.kind == "email.send", Job.status == JobStatus.QUEUED)
        .order_by(Job.created_at)
    )
    return [dict(j.payload) for j in jobs]


def emails_to(db: Session, address: str) -> list[dict[str, Any]]:
    return [e for e in queued_emails(db) if e["to"] == address]


def token_in(email: dict[str, Any]) -> str:
    """The token from an email's link (links carry it in the fragment: ...#token=...)."""
    link = str(email["params"]["link"])
    assert "#token=" in link, link
    return link.split("#token=", 1)[1]
