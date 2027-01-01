"""Inactive accounts (RETENTION_ENABLED): warn, warn again, then schedule deletion.

Activity is any authenticated request; `touch` records it at most once a day. Deletion goes
through the normal grace period, so the person still gets a cancel link.
"""

import logging
from datetime import UTC, datetime, timedelta

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.core.email import send_email
from app.models import User
from app.services import deletion
from app.services.accounts import link

logger = logging.getLogger(__name__)

SWEEP_KIND = "retention.sweep"
TOUCH_EVERY = timedelta(days=1)


def touch(db: Session, user: User, now: datetime | None = None) -> None:
    now = now or datetime.now(UTC)
    if user.last_active_at is not None and now - user.last_active_at < TOUCH_EVERY:
        return
    user.last_active_at = now
    user.inactivity_notice = 0
    db.flush()


def sweep(db: Session, now: datetime | None = None) -> int:
    """Send due warnings and schedule due deletions. Returns how many accounts it acted on."""
    settings = get_settings()
    if not settings.retention_enabled:
        return 0
    now = now or datetime.now(UTC)
    warn_days = settings.retention_warn_day_list
    delete_days = settings.retention_delete_days
    first_threshold = min([*warn_days, delete_days])
    candidates = db.scalars(
        select(User).where(
            User.purge_after.is_(None),
            User.last_active_at <= now - timedelta(days=first_threshold),
        )
    )
    acted = 0
    for user in candidates:
        idle = (now - user.last_active_at).days
        if idle >= delete_days:
            deletion.schedule(db, user, now=now)
            logger.info("retention_deletion_scheduled", extra={"user_id": str(user.id)})
            acted += 1
            continue
        stage = sum(1 for d in warn_days if idle >= d)
        if stage > user.inactivity_notice:
            user.inactivity_notice = stage
            send_email(
                db,
                user.email,
                "inactivity_warning",
                {
                    "name": user.display_name,
                    "days_left": str(delete_days - idle),
                    "link": link("/login"),
                },
            )
            logger.info("retention_warning", extra={"user_id": str(user.id), "stage": stage})
            acted += 1
    db.flush()
    return acted
