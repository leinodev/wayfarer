"""Finance API models. Amounts are Decimal on the way in and plain numbers on the way out."""

from datetime import date
from decimal import Decimal
from typing import Annotated, Any, Literal, Self
from uuid import UUID

from pydantic import (
    AfterValidator,
    BaseModel,
    ConfigDict,
    Field,
    PlainSerializer,
    StringConstraints,
    model_validator,
)

from app.schemas.common import OUT_CONFIG
from app.schemas.group import GroupColor
from app.schemas.link import GoalRef
from modules.finances.models import (
    MAX_NOTES_LENGTH,
    MAX_TITLE_LENGTH,
    AssetType,
    CategoryScope,
    FieldType,
    Frequency,
    ItemKind,
    MarkStatus,
)
from modules.finances.services.fx import CURRENCIES

MAX_FIELDS_PER_CATEGORY = 30
MAX_OPTIONS = 30


def _currency(code: str) -> str:
    if code not in CURRENCIES:
        raise ValueError("Unsupported currency")
    return code


def _unique[T](values: list[T]) -> list[T]:
    if len(set(values)) != len(values):
        raise ValueError("Values must be unique")
    return values


Currency = Annotated[str, AfterValidator(_currency)]
ReminderDays = Annotated[
    list[Annotated[int, Field(ge=0, le=60)]], Field(max_length=5), AfterValidator(_unique)
]
CategoryName = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=60)]
FieldLabel = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=60)]
Option = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=40)]
Options = Annotated[list[Option], AfterValidator(_unique)]


def check_options(field_type: FieldType, options: list[str] | None) -> None:
    """Select fields need 1-30 choices; no other type has any. Raises ValueError."""
    if field_type == FieldType.SELECT:
        if not options or len(options) > MAX_OPTIONS:
            raise ValueError(f"A choice field needs 1 to {MAX_OPTIONS} options")
    elif options is not None:
        raise ValueError("Only choice fields have options")


class FinSettingsIn(BaseModel):
    base_currency: Currency


class FinSettingsOut(BaseModel):
    model_config = OUT_CONFIG

    base_currency: str


class FinCategoryIn(BaseModel):
    name: CategoryName
    color: GroupColor
    applies_to: CategoryScope = CategoryScope.BOTH
    default_frequency: Frequency | None = None
    default_reminder_days: ReminderDays | None = None


class FinCategoryUpdate(BaseModel):
    name: CategoryName | None = None
    color: GroupColor | None = None
    applies_to: CategoryScope | None = None
    default_frequency: Frequency | None = None
    default_reminder_days: ReminderDays | None = None
    sort_order: int | None = Field(default=None, ge=0)


class FinFieldIn(BaseModel):
    label: FieldLabel
    type: FieldType = FieldType.TEXT
    options: Options | None = None
    required: bool = False

    @model_validator(mode="after")
    def _options_match_type(self) -> Self:
        check_options(self.type, self.options)
        return self


class FinFieldUpdate(BaseModel):
    label: FieldLabel | None = None
    options: Options | None = None
    required: bool | None = None
    sort_order: int | None = Field(default=None, ge=0)


class FinFieldOut(BaseModel):
    model_config = OUT_CONFIG

    id: UUID
    key: str
    label: str
    type: FieldType
    options: list[str] | None
    required: bool
    sort_order: int


class FinCategoryOut(BaseModel):
    model_config = OUT_CONFIG

    id: UUID
    name: str
    color: GroupColor
    applies_to: CategoryScope
    default_frequency: Frequency | None
    default_reminder_days: list[int] | None
    sort_order: int
    fields: list[FinFieldOut]
    item_count: int


# --- items -------------------------------------------------------------------------------------

MAX_CATEGORIES_PER_ITEM = 20

Amount = Annotated[Decimal, Field(gt=0, max_digits=14, decimal_places=2)]
#: Decimals go out as JSON numbers; two decimal places fit a double exactly enough for display.
Money = Annotated[Decimal, PlainSerializer(float, return_type=float, when_used="json")]
Title = Annotated[
    str, StringConstraints(strip_whitespace=True, min_length=1, max_length=MAX_TITLE_LENGTH)
]
Notes = Annotated[str, Field(max_length=MAX_NOTES_LENGTH)]
CategoryIds = Annotated[
    list[UUID], Field(max_length=MAX_CATEGORIES_PER_ITEM), AfterValidator(_unique)
]


TripIds = Annotated[list[UUID], Field(max_length=50)]


class FinTripRef(BaseModel):
    """A trip of the travelling module, as finances shows it."""

    id: UUID
    title: str
    start_date: date
    end_date: date


class FinItemIn(BaseModel):
    kind: ItemKind
    title: Title
    amount: Amount
    currency: Currency
    frequency: Frequency
    start_date: date
    end_date: date | None = None
    reminder_days: ReminderDays = []
    goal_id: UUID | None = None
    asset_id: UUID | None = None
    category_ids: CategoryIds = []
    #: Trips of the travelling module (only accepted while it is enabled).
    trip_ids: TripIds = []
    field_values: dict[str, Any] = {}
    notes: Notes = ""

    @model_validator(mode="after")
    def _dates_in_order(self) -> Self:
        if self.end_date is not None and self.end_date < self.start_date:
            raise ValueError("The end date cannot be before the start date")
        return self


class FinItemUpdate(BaseModel):
    kind: ItemKind | None = None
    title: Title | None = None
    amount: Amount | None = None
    currency: Currency | None = None
    frequency: Frequency | None = None
    start_date: date | None = None
    end_date: date | None = None
    reminder_days: ReminderDays | None = None
    goal_id: UUID | None = None
    asset_id: UUID | None = None
    category_ids: CategoryIds | None = None
    trip_ids: TripIds | None = None
    field_values: dict[str, Any] | None = None
    notes: Notes | None = None
    archived: bool | None = None


class FinCategoryRef(BaseModel):
    model_config = OUT_CONFIG

    id: UUID
    name: str
    color: str


class FinAssetRef(BaseModel):
    """The asset an item comes from."""

    id: UUID
    name: str
    type: AssetType
    liability: bool


class FinLinkRef(BaseModel):
    """The other end of a funding connection."""

    link_id: UUID
    id: UUID
    title: str
    share_pct: Money | None
    amount: Money | None


class FinItemOut(BaseModel):
    model_config = OUT_CONFIG

    id: UUID
    kind: ItemKind
    title: str
    amount: Money
    currency: str
    frequency: Frequency
    start_date: date
    end_date: date | None
    reminder_days: list[int]
    goal_id: UUID | None
    goal: GoalRef | None
    goal_missing: bool
    asset_id: UUID | None
    asset: FinAssetRef | None
    notes: str
    field_values: dict[str, Any]
    archived: bool
    categories: list[FinCategoryRef]
    trips: list[FinTripRef]
    funded_by: list[FinLinkRef]
    funds: list[FinLinkRef]
    next_occurrence: date | None
    #: In the user's base currency at the latest known rate; None when no rate is cached.
    amount_base: Money | None
    monthly_base: Money | None


class FinTripItemsIn(BaseModel):
    """Replaces the incomes and expenses bound to one trip."""

    item_ids: Annotated[list[UUID], Field(max_length=200)]


class FinTripItemOut(BaseModel):
    id: UUID
    title: str
    kind: ItemKind
    amount: Money
    currency: str
    frequency: Frequency
    #: What it adds to the trip in the base currency; None when a rate is missing.
    amount_base: Money | None


class FinTripMoneyOut(BaseModel):
    trip_id: UUID
    base_currency: str
    spent: Money
    earned: Money
    #: Items left out of the totals because a rate is missing.
    missing_rates: int
    items: list[FinTripItemOut]


# --- assets ------------------------------------------------------------------------------------

#: An asset's worth, or what is still owed on a liability. Zero is allowed (an emptied account).
Worth = Annotated[Decimal, Field(ge=0, max_digits=16, decimal_places=2)]


class FinAssetFieldOut(BaseModel):
    key: str
    label: str
    type: FieldType
    options: list[str] | None
    hint: str | None


class FinAssetTypeOut(BaseModel):
    type: AssetType
    label: str
    group: str
    liability: bool
    fields: list[FinAssetFieldOut]


class FinAssetIn(BaseModel):
    type: AssetType
    name: Title
    currency: Currency
    #: Optional: many assets (a bank account, say) have no worth of their own.
    value: Worth | None = None
    #: The day of `value`; today when left out.
    value_on: date | None = None
    acquired_on: date | None = None
    acquired_price: Worth | None = None
    goal_id: UUID | None = None
    details: dict[str, Any] = {}
    notes: Notes = ""


class FinAssetUpdate(BaseModel):
    type: AssetType | None = None
    name: Title | None = None
    currency: Currency | None = None
    #: Records a valuation (on `value_on`, or today); history is kept.
    value: Worth | None = None
    value_on: date | None = None
    acquired_on: date | None = None
    acquired_price: Worth | None = None
    goal_id: UUID | None = None
    details: dict[str, Any] | None = None
    notes: Notes | None = None
    archived: bool | None = None


class FinAssetItemOut(BaseModel):
    id: UUID
    kind: ItemKind
    title: str
    frequency: Frequency
    #: Per month in the base currency; None for one-time items or when no rate is cached.
    monthly_base: Money | None


class FinAssetOut(BaseModel):
    id: UUID
    type: AssetType
    liability: bool
    name: str
    currency: str
    #: The latest valuation; None when the asset has never been valued.
    value: Money | None
    value_on: date | None
    value_base: Money | None
    acquired_on: date | None
    acquired_price: Money | None
    goal_id: UUID | None
    goal: GoalRef | None
    goal_missing: bool
    details: dict[str, Any]
    notes: str
    archived: bool
    items: list[FinAssetItemOut]
    monthly_income_base: Money
    monthly_expense_base: Money
    monthly_net_base: Money


class FinValuationIn(BaseModel):
    valued_on: date
    value: Worth


class FinValuationOut(BaseModel):
    model_config = OUT_CONFIG

    id: UUID
    valued_on: date
    value: Money


class FinNetWorthPointOut(BaseModel):
    date: date
    net: Money


class FinNetWorthWarningOut(BaseModel):
    asset_id: str
    code: Literal["no_rate"]


class FinNetWorthOut(BaseModel):
    """What the user owns minus what they owe. Never part of income/expense flows."""

    base_currency: str
    assets: Money
    liabilities: Money
    net: Money
    #: Assets and liabilities without any valuation (not counted, not zero).
    unvalued: int
    warnings: list[FinNetWorthWarningOut]
    #: Net worth at the end of each of the last 12 months, then today.
    history: list[FinNetWorthPointOut]


# --- links -------------------------------------------------------------------------------------

SharePct = Annotated[Decimal, Field(gt=0, le=100, max_digits=5, decimal_places=2)]


class FinLinkIn(BaseModel):
    income_id: UUID
    expense_id: UUID
    share_pct: SharePct | None = None
    amount: Amount | None = None

    @model_validator(mode="after")
    def _share_or_amount(self) -> Self:
        if self.share_pct is not None and self.amount is not None:
            raise ValueError("Set a share or an amount, not both")
        return self


class FinLinkUpdate(BaseModel):
    share_pct: SharePct | None = None
    amount: Amount | None = None


class FinLinkOut(BaseModel):
    model_config = OUT_CONFIG

    id: UUID
    income_id: UUID
    expense_id: UUID
    share_pct: Money | None
    amount: Money | None
    #: Base currency per month for two recurring items; None for one-time items or no rate.
    allocation: Money | None


# --- occurrences, calendar, reminders -----------------------------------------------------------


class FinOccurrenceIn(BaseModel):
    status: MarkStatus
    actual_amount: Amount | None = None


class FinOccurrenceOut(BaseModel):
    model_config = OUT_CONFIG

    item_id: UUID
    occurs_on: date
    status: MarkStatus
    actual_amount: Money | None


class FinCalendarEntryOut(BaseModel):
    date: date
    item_id: UUID
    kind: ItemKind
    title: str
    amount: Money
    currency: str
    amount_base: Money | None
    status: Literal["paid", "skipped", "overdue", "due", "upcoming"]


class FinReminderOut(BaseModel):
    item_id: UUID
    title: str
    amount: Money
    currency: str
    amount_base: Money | None
    occurs_on: date
    days: int


# --- graph -------------------------------------------------------------------------------------


class FinRangeOut(BaseModel):
    model_config = ConfigDict(populate_by_name=True)

    start: date = Field(alias="from")
    end: date = Field(alias="to")


class FinGraphNodeOut(BaseModel):
    id: str
    type: Literal["income", "expense", "category", "goal", "asset", "liability"]
    label: str
    value: Money
    frequency: Frequency | None
    goal_missing: bool | None
    over_allocated: bool
    #: Category colour (a group colour name); null for other nodes.
    color: str | None = None


class FinGraphEdgeOut(BaseModel):
    source: str
    target: str
    type: Literal["funds", "categorized", "caused_by", "generates"]
    value: Money | None


class FinGraphTotalsOut(BaseModel):
    income: Money
    expense: Money
    net: Money
    unallocated: Money
    unfunded: Money
    over_committed: list[str]


class FinGraphWarningOut(BaseModel):
    item_id: str
    code: Literal["no_rate"]


class FinanceGraphOut(BaseModel):
    window: str
    range: FinRangeOut | None
    base_currency: str
    nodes: list[FinGraphNodeOut]
    edges: list[FinGraphEdgeOut]
    totals: FinGraphTotalsOut
    warnings: list[FinGraphWarningOut]
