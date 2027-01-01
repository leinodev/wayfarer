"""Finance tables. Foreign keys stay inside the module; owners and goals are plain UUIDs."""

import uuid
from datetime import date, datetime
from decimal import Decimal
from enum import StrEnum
from typing import Any

from sqlalchemy import (
    Boolean,
    CheckConstraint,
    Date,
    ForeignKey,
    Index,
    Integer,
    Numeric,
    SmallInteger,
    String,
    Text,
    UniqueConstraint,
    func,
    text,
)
from sqlalchemy.dialects.postgresql import ARRAY, JSONB
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db.base import IdMixin, TimestampMixin
from app.models.goal import pg_enum
from modules.finances.db import FinBase, FinOwnedMixin

MAX_TITLE_LENGTH = 120
MAX_NOTES_LENGTH = 5000
MAX_CATEGORY_NAME = 60
MAX_REMINDERS = 5


class ItemKind(StrEnum):
    INCOME = "income"
    EXPENSE = "expense"


class Frequency(StrEnum):
    ONCE = "once"
    WEEKLY = "weekly"
    BIWEEKLY = "biweekly"
    MONTHLY = "monthly"
    QUARTERLY = "quarterly"
    SEMIANNUAL = "semiannual"
    ANNUAL = "annual"


class CategoryScope(StrEnum):
    INCOME = "income"
    EXPENSE = "expense"
    BOTH = "both"


class FieldType(StrEnum):
    TEXT = "text"
    NUMBER = "number"
    MONEY = "money"
    DATE = "date"
    SELECT = "select"
    BOOLEAN = "boolean"
    URL = "url"


class MarkStatus(StrEnum):
    PAID = "paid"
    SKIPPED = "skipped"


class AssetType(StrEnum):
    """What the user owns or owes. Liabilities are listed in services.assets.LIABILITIES."""

    CURRENT_ACCOUNT = "current_account"
    SAVINGS_ACCOUNT = "savings_account"
    TERM_DEPOSIT = "term_deposit"
    CASH = "cash"
    E_WALLET = "e_wallet"
    LISTED_SHARES = "listed_shares"
    PRIVATE_SHARES = "private_shares"
    FUND = "fund"
    BOND = "bond"
    BROKERAGE_ACCOUNT = "brokerage_account"
    PENSION = "pension"
    CRYPTO = "crypto"
    PRECIOUS_METAL = "precious_metal"
    REAL_ESTATE = "real_estate"
    VEHICLE = "vehicle"
    VALUABLES = "valuables"
    EQUIPMENT = "equipment"
    BUSINESS = "business"
    INTELLECTUAL_PROPERTY = "intellectual_property"
    LOAN_GIVEN = "loan_given"
    INSURANCE_POLICY = "insurance_policy"
    OTHER = "other"
    MORTGAGE = "mortgage"
    LOAN = "loan"
    CREDIT_CARD = "credit_card"
    DEBT_OWED = "debt_owed"


_EMPTY_DAYS = text("'{}'::smallint[]")


class FinSettings(TimestampMixin, FinBase):
    __tablename__ = "fin_settings"

    user_id: Mapped[uuid.UUID] = mapped_column(primary_key=True)
    base_currency: Mapped[str] = mapped_column(String(3), default="EUR", server_default="EUR")


class FinCategory(IdMixin, TimestampMixin, FinOwnedMixin, FinBase):
    """A user-defined class of items; it adds typed fields and schedule defaults."""

    __tablename__ = "fin_categories"
    __table_args__ = (
        Index(
            "uq_fin_categories_user_id_name_lower", "user_id", func.lower(text("name")), unique=True
        ),
    )

    name: Mapped[str] = mapped_column(String(MAX_CATEGORY_NAME))
    color: Mapped[str] = mapped_column(String(20))
    applies_to: Mapped[CategoryScope] = mapped_column(
        pg_enum(CategoryScope, "fin_category_scope"),
        default=CategoryScope.BOTH,
        server_default=CategoryScope.BOTH.value,
    )
    default_frequency: Mapped[Frequency | None] = mapped_column(pg_enum(Frequency, "fin_frequency"))
    default_reminder_days: Mapped[list[int] | None] = mapped_column(ARRAY(SmallInteger))
    sort_order: Mapped[int] = mapped_column(Integer, default=0, server_default="0")

    fields: Mapped[list["FinCategoryField"]] = relationship(
        cascade="all, delete-orphan",
        passive_deletes=True,
        order_by="(FinCategoryField.sort_order, FinCategoryField.created_at)",
        lazy="raise",
    )


class FinCategoryField(IdMixin, TimestampMixin, FinOwnedMixin, FinBase):
    __tablename__ = "fin_category_fields"
    __table_args__ = (UniqueConstraint("category_id", "key"),)

    category_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("fin_categories.id", ondelete="CASCADE"), index=True
    )
    key: Mapped[str] = mapped_column(String(40))
    label: Mapped[str] = mapped_column(String(60))
    type: Mapped[FieldType] = mapped_column(pg_enum(FieldType, "fin_field_type"))
    #: Choices for `select` fields.
    options: Mapped[list[str] | None] = mapped_column(JSONB)
    required: Mapped[bool] = mapped_column(Boolean, default=False, server_default="false")
    sort_order: Mapped[int] = mapped_column(Integer, default=0, server_default="0")


class FinAsset(IdMixin, TimestampMixin, FinOwnedMixin, FinBase):
    """Something the user owns or owes. Its worth is optional and lives in valuations only.

    The worth never enters income/expense flows; it only feeds the net-worth figure.
    """

    __tablename__ = "fin_assets"
    __table_args__ = (
        CheckConstraint(
            "acquired_price IS NULL OR acquired_price >= 0", name="acquired_price_not_negative"
        ),
        CheckConstraint(f"char_length(notes) <= {MAX_NOTES_LENGTH}", name="notes_length"),
    )

    type: Mapped[AssetType] = mapped_column(pg_enum(AssetType, "fin_asset_type"))
    name: Mapped[str] = mapped_column(String(MAX_TITLE_LENGTH))
    currency: Mapped[str] = mapped_column(String(3))
    acquired_on: Mapped[date | None] = mapped_column(Date)
    acquired_price: Mapped[Decimal | None] = mapped_column(Numeric(16, 2))
    #: A core goal, by id only (may dangle, like an item's).
    goal_id: Mapped[uuid.UUID | None] = mapped_column()
    notes: Mapped[str] = mapped_column(Text, default="", server_default="")
    #: {built-in field key: value} for the asset's type (services.assets.ASSET_TYPES).
    details: Mapped[dict[str, Any]] = mapped_column(
        JSONB, default=dict, server_default=text("'{}'::jsonb")
    )
    archived_at: Mapped[datetime | None] = mapped_column()


class FinAssetValuation(IdMixin, FinOwnedMixin, FinBase):
    """What an asset was worth (or a liability still owed) on a day. The latest is current."""

    __tablename__ = "fin_asset_valuations"
    __table_args__ = (
        UniqueConstraint("asset_id", "valued_on"),
        CheckConstraint("value >= 0", name="value_not_negative"),
    )

    asset_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("fin_assets.id", ondelete="CASCADE"), index=True
    )
    valued_on: Mapped[date] = mapped_column(Date)
    value: Mapped[Decimal] = mapped_column(Numeric(16, 2))


class FinItem(IdMixin, TimestampMixin, FinOwnedMixin, FinBase):
    """An income or an expense: one-time, or recurring from start_date (until end_date)."""

    __tablename__ = "fin_items"
    __table_args__ = (
        CheckConstraint("amount > 0", name="amount_positive"),
        CheckConstraint("end_date IS NULL OR end_date >= start_date", name="end_after_start"),
        CheckConstraint(f"cardinality(reminder_days) <= {MAX_REMINDERS}", name="reminder_count"),
        CheckConstraint(f"char_length(notes) <= {MAX_NOTES_LENGTH}", name="notes_length"),
        Index("ix_fin_items_user_id_goal_id", "user_id", "goal_id"),
        Index("ix_fin_items_user_id_kind", "user_id", "kind"),
    )

    kind: Mapped[ItemKind] = mapped_column(pg_enum(ItemKind, "fin_item_kind"))
    title: Mapped[str] = mapped_column(String(MAX_TITLE_LENGTH))
    amount: Mapped[Decimal] = mapped_column(Numeric(14, 2))
    currency: Mapped[str] = mapped_column(String(3))
    frequency: Mapped[Frequency] = mapped_column(pg_enum(Frequency, "fin_frequency"))
    start_date: Mapped[date] = mapped_column(Date)
    end_date: Mapped[date | None] = mapped_column(Date)
    #: Show a reminder this many days before each due date (expenses only).
    reminder_days: Mapped[list[int]] = mapped_column(
        ARRAY(SmallInteger), default=list, server_default=_EMPTY_DAYS
    )
    #: A core goal, by id only. It may dangle after the goal is deleted (shown as "removed").
    goal_id: Mapped[uuid.UUID | None] = mapped_column()
    #: The asset this income or expense comes from, if any.
    asset_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("fin_assets.id", ondelete="SET NULL"), index=True
    )
    notes: Mapped[str] = mapped_column(Text, default="", server_default="")
    #: {category field id: value}, validated against the item's categories.
    field_values: Mapped[dict[str, Any]] = mapped_column(
        JSONB, default=dict, server_default=text("'{}'::jsonb")
    )
    archived_at: Mapped[datetime | None] = mapped_column()

    categories: Mapped[list[FinCategory]] = relationship(
        secondary="fin_item_categories", viewonly=True, lazy="raise", order_by=FinCategory.name
    )


class FinItemCategory(FinOwnedMixin, FinBase):
    __tablename__ = "fin_item_categories"

    item_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("fin_items.id", ondelete="CASCADE"), primary_key=True
    )
    category_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("fin_categories.id", ondelete="CASCADE"), primary_key=True, index=True
    )


class FinItemTrip(FinOwnedMixin, FinBase):
    """An income or expense belongs to a trip of the travelling module (many-to-many)."""

    __tablename__ = "fin_item_trips"

    item_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("fin_items.id", ondelete="CASCADE"), primary_key=True
    )
    #: A trip by id only: the travelling module may be off, and it keeps its own tables.
    trip_id: Mapped[uuid.UUID] = mapped_column(primary_key=True, index=True)


class FinLink(IdMixin, TimestampMixin, FinOwnedMixin, FinBase):
    """An income funds an expense: a share of each occurrence, a fixed amount, or all of it."""

    __tablename__ = "fin_links"
    __table_args__ = (
        UniqueConstraint("income_id", "expense_id"),
        CheckConstraint("income_id <> expense_id", name="not_self"),
        CheckConstraint("share_pct IS NULL OR (share_pct > 0 AND share_pct <= 100)", name="share"),
        CheckConstraint("amount IS NULL OR amount > 0", name="amount_positive"),
        CheckConstraint("share_pct IS NULL OR amount IS NULL", name="share_or_amount"),
    )

    income_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("fin_items.id", ondelete="CASCADE"), index=True
    )
    expense_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("fin_items.id", ondelete="CASCADE"), index=True
    )
    share_pct: Mapped[Decimal | None] = mapped_column(Numeric(5, 2))
    amount: Mapped[Decimal | None] = mapped_column(Numeric(14, 2))


class FinOccurrenceMark(IdMixin, FinOwnedMixin, FinBase):
    """One occurrence of an item marked paid (optionally with the real amount) or skipped."""

    __tablename__ = "fin_occurrence_marks"
    __table_args__ = (
        UniqueConstraint("item_id", "occurs_on"),
        CheckConstraint("actual_amount IS NULL OR actual_amount > 0", name="actual_positive"),
    )

    item_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("fin_items.id", ondelete="CASCADE"), index=True
    )
    occurs_on: Mapped[date] = mapped_column(Date)
    status: Mapped[MarkStatus] = mapped_column(
        pg_enum(MarkStatus, "fin_mark_status"),
        default=MarkStatus.PAID,
        server_default=MarkStatus.PAID.value,
    )
    actual_amount: Mapped[Decimal | None] = mapped_column(Numeric(14, 2))
    marked_at: Mapped[datetime] = mapped_column(server_default=func.now())


class FinFxRate(FinBase):
    """Reference rate EUR -> quote on a business day. Global: holds no user data."""

    __tablename__ = "fin_fx_rates"

    day: Mapped[date] = mapped_column(Date, primary_key=True)
    quote: Mapped[str] = mapped_column(String(3), primary_key=True)
    rate: Mapped[Decimal] = mapped_column(Numeric(18, 8))
    fetched_at: Mapped[datetime] = mapped_column(server_default=func.now())
