"""The bars a page's months are drawn as (the owner's choice, 2026-12-28; reference/ui-look.md, "Months as bars"): one
figure a month, from the first month with an entry to this one, and always at least six (2026-12-29), so that the row is
full; a tap goes to any of them."""

from __future__ import annotations

from collections.abc import Iterable
from dataclasses import dataclass
from datetime import date
from decimal import Decimal

ZERO = Decimal("0.00")
# How many the apps show at a time, and the fewest there are once there is an entry (a card's bills too).
LEAST_BARS = 6


@dataclass
class MonthBar:
    # `YYYY-MM`.
    month: str
    amount: Decimal


def month_bars(figures: Iterable[tuple[date, Decimal]], today: date, running: bool = False) -> list[MonthBar]:
    """Each month's figure, oldest first, a month with nothing in it included: what its days came to or, `running`, what
    they left (a balance at the month's end). A day still to come is not counted."""
    totals: dict[tuple[int, int], Decimal] = {}
    for day, amount in figures:
        if day <= today:
            key = (day.year, day.month)
            totals[key] = totals.get(key, ZERO) + amount
    bars: list[MonthBar] = []
    if not totals:
        return bars
    oldest = today.year * 12 + today.month - LEAST_BARS
    (year, month), held = min(*totals, (oldest // 12, oldest % 12 + 1)), ZERO
    while (year, month) <= (today.year, today.month):
        came = totals.get((year, month), ZERO)
        held += came
        bars.append(MonthBar(f"{year:04d}-{month:02d}", held if running else came))
        year, month = (year + 1, 1) if month == 12 else (year, month + 1)
    return bars
