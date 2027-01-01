"""Billing state for hosted Wayfarer (BILLING=stripe). Unused when billing is off."""

import uuid
from datetime import datetime
from typing import Any

from sqlalchemy import Connection, ForeignKey, Integer, String, Table, event, func, text
from sqlalchemy.orm import Mapped, mapped_column

from app.db.base import Base, IdMixin, TimestampMixin


class Subscription(IdMixin, TimestampMixin, Base):
    """The user's Stripe customer and current plan. No row: trial, then Free."""

    __tablename__ = "subscriptions"

    user_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("users.id", ondelete="CASCADE"), unique=True
    )
    #: free | plus_monthly | plus_yearly | founder_lifetime
    plan: Mapped[str] = mapped_column(String(32), default="free", server_default="free")
    #: Stripe's subscription status (active, trialing, past_due, canceled, ...); `active` for
    #: founders; None before the first purchase.
    status: Mapped[str | None] = mapped_column(String(32))
    stripe_customer_id: Mapped[str | None] = mapped_column(String(255), unique=True)
    stripe_subscription_id: Mapped[str | None] = mapped_column(String(255), unique=True)
    current_period_end: Mapped[datetime | None]
    cancel_at: Mapped[datetime | None]
    #: `created` of the last subscription event applied; older ones arrive out of order.
    last_event_at: Mapped[datetime | None]


class BillingEvent(Base):
    """Stripe events already handled, so a redelivered webhook changes nothing."""

    __tablename__ = "billing_events"

    id: Mapped[str] = mapped_column(String(255), primary_key=True)
    type: Mapped[str] = mapped_column(String(128))
    created_at: Mapped[datetime] = mapped_column(server_default=func.now())


class BillingCounter(Base):
    """Counters taken under a row lock; one row: `founder` (lifetime seats sold)."""

    __tablename__ = "billing_counters"

    name: Mapped[str] = mapped_column(String(64), primary_key=True)
    used: Mapped[int] = mapped_column(Integer, default=0, server_default="0")


@event.listens_for(BillingCounter.__table__, "after_create")
def _insert_founder_row(target: Table, connection: Connection, **kw: Any) -> None:
    """Migration 0013 inserts the row; this does the same for metadata.create_all (tests)."""
    connection.execute(text("INSERT INTO billing_counters (name, used) VALUES ('founder', 0)"))
