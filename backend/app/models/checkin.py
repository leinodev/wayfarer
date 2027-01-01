from datetime import date
from decimal import Decimal

from sqlalchemy import CheckConstraint, Numeric, SmallInteger, Text, UniqueConstraint, false
from sqlalchemy.orm import Mapped, mapped_column

from app.db.base import Base, IdMixin, TimestampMixin, UserOwnedMixin

CHECKIN_RATINGS = ("mood", "energy", "stress", "productivity")


class DailyCheckin(IdMixin, TimestampMixin, UserOwnedMixin, Base):
    __tablename__ = "daily_checkins"
    __table_args__ = (
        UniqueConstraint("user_id", "checkin_date"),
        *(
            CheckConstraint(f"{field} BETWEEN 1 AND 5", name=f"{field}_range")
            for field in CHECKIN_RATINGS
        ),
        CheckConstraint("sleep_hours BETWEEN 0 AND 24", name="sleep_hours_range"),
    )

    checkin_date: Mapped[date]
    mood: Mapped[int | None] = mapped_column(SmallInteger)
    energy: Mapped[int | None] = mapped_column(SmallInteger)
    stress: Mapped[int | None] = mapped_column(SmallInteger)
    productivity: Mapped[int | None] = mapped_column(SmallInteger)
    sleep_hours: Mapped[Decimal | None] = mapped_column(Numeric(3, 1))
    note: Mapped[str | None] = mapped_column(Text)
    #: Planted by the sample data; saving the day through the API makes it the user's own.
    is_demo: Mapped[bool] = mapped_column(default=False, server_default=false())
