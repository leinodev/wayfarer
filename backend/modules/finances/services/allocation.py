"""How much of one expense occurrence a funding connection covers (in the expense currency)."""

from decimal import ROUND_HALF_UP, Decimal

CENT = Decimal("0.01")


def allocate(occurrence: Decimal, share_pct: Decimal | None, amount: Decimal | None) -> Decimal:
    """`share_pct` of the occurrence, or a fixed `amount` capped at it, or all of it."""
    if share_pct is not None:
        return (occurrence * share_pct / 100).quantize(CENT, rounding=ROUND_HALF_UP)
    if amount is not None:
        return min(amount, occurrence)
    return occurrence
