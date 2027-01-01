"""Delete my account: re-authenticate, wait out the grace period (cancellable), then purge.

The purge removes, in order: each module's rows (every known module, enabled or not: turning
a module off keeps its data), the user's objects in storage (`users/{id}/`), the address from
the email provider's suppression lists, and finally the user row, whose foreign keys cascade
to every core table. Billing (phase 7) adds the Stripe customer here.
"""

import logging
from collections.abc import Sequence
from datetime import UTC, datetime, timedelta

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.billing import service as billing
from app.core.config import get_settings
from app.core.email import EmailSender, send_email
from app.core.modules import KNOWN_MODULES, ModuleSpec, load_modules
from app.core.security import bump_sessions
from app.core.storage import Storage
from app.models import EmailTokenPurpose, User
from app.services import account_tokens
from app.services.accounts import LinkExpiredError, link
from app.services.portability import delete_module_data

logger = logging.getLogger(__name__)
P = EmailTokenPurpose

PURGE_KIND = "accounts.purge_due"


def _day(when: datetime) -> str:
    return f"{when.day} {when:%B %Y}"


def schedule(db: Session, user: User, now: datetime | None = None) -> datetime:
    """Start the grace period: sign out everywhere and email a link to cancel."""
    now = now or datetime.now(UTC)
    purge_after = now + timedelta(days=get_settings().deletion_grace_days)
    user.deletion_requested_at = now
    user.purge_after = purge_after
    bump_sessions(user)
    billing.on_deletion_scheduled(db, user)
    token = account_tokens.issue(db, P.CANCEL_DELETION, user.email, user_id=user.id, now=now)
    send_email(
        db,
        user.email,
        "deletion_scheduled",
        {
            "name": user.display_name,
            "date": _day(purge_after),
            "link": link("/cancel-deletion", token),
        },
    )
    db.flush()
    logger.info("deletion_scheduled", extra={"user_id": str(user.id)})
    return purge_after


def send_confirmation(db: Session, user: User) -> None:
    """Accounts without a password prove it's them through their inbox."""
    token = account_tokens.issue(db, P.CONFIRM_DELETION, user.email, user_id=user.id)
    send_email(
        db,
        user.email,
        "deletion_confirm",
        {"name": user.display_name, "link": link("/confirm-deletion", token)},
    )


def _user_for(db: Session, raw: str, purpose: EmailTokenPurpose) -> User:
    row = account_tokens.consume(db, raw, purpose)
    user = db.get(User, row.user_id) if row is not None and row.user_id else None
    if user is None or user.email != (row.email if row else None):
        raise LinkExpiredError()
    return user


def confirm_with_token(db: Session, raw: str) -> tuple[User, datetime]:
    user = _user_for(db, raw, P.CONFIRM_DELETION)
    if user.purge_after is not None:
        return user, user.purge_after
    return user, schedule(db, user)


def cancel(db: Session, user: User) -> None:
    if user.purge_after is None:
        return
    user.purge_after = None
    user.deletion_requested_at = None
    send_email(db, user.email, "deletion_cancelled", {"name": user.display_name})
    db.flush()
    logger.info("deletion_cancelled", extra={"user_id": str(user.id)})


def cancel_with_token(db: Session, raw: str) -> User:
    user = _user_for(db, raw, P.CANCEL_DELETION)
    if user.purge_after is None:
        raise LinkExpiredError()
    cancel(db, user)
    return user


def purge_specs() -> list[ModuleSpec]:
    """Every module the code knows, whether or not it is switched on."""
    return load_modules(KNOWN_MODULES)


def purge_user(
    db: Session, user: User, specs: Sequence[ModuleSpec], storage: Storage, sender: EmailSender
) -> None:
    user_id, email = user.id, user.email
    module_rows = delete_module_data(db, user_id, specs)
    keys = storage.list_keys(f"users/{user_id}/")
    if keys:
        storage.delete(keys)
    settings = get_settings()
    try:
        sender.remove_suppression(
            email, [settings.postmark_transactional_stream, settings.postmark_broadcast_stream]
        )
    except Exception:
        logger.warning("suppression_removal_failed", extra={"user_id": str(user_id)})
    billing.on_purge(db, user)
    send_email(db, email, "account_deleted", {"name": user.display_name})
    db.delete(user)
    db.flush()
    logger.info(
        "account_purged",
        extra={"user_id": str(user_id), "module_rows": module_rows, "objects": len(keys)},
    )


def purge_due(
    db: Session,
    specs: Sequence[ModuleSpec],
    storage: Storage,
    sender: EmailSender,
    now: datetime | None = None,
) -> int:
    now = now or datetime.now(UTC)
    due = list(db.scalars(select(User).where(User.purge_after <= now).order_by(User.purge_after)))
    for user in due:
        purge_user(db, user, specs, storage, sender)
    return len(due)
