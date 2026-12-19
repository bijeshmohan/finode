"""How a category's month reads on its page (/api/views/categories/{id}): what was spent of what there was, and its
bar. The Budgets page that also read from here went with classic envelopes (2026-12-19)."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import date
from decimal import Decimal

from ..schemas.budget import BudgetLine
from .budget import month_start

ZERO = Decimal("0.00")


def parse_month(value: str) -> date:
    """'2026-10' (or any date) -> the first day of that month; the current month when empty or unreadable."""
    value = (value or "").strip()
    try:
        if len(value) == 7:
            return month_start(date.fromisoformat(value + "-01"))
        return month_start(date.fromisoformat(value)) if value else month_start(None)
    except ValueError:
        return month_start(None)


@dataclass
class Reading:
    """How a row reads: what was spent of what there was to spend ("1,761.00 / 6,000.00", the owner's choice,
    2026-11-30: option A of https://claude.ai/artifact/JraLBXuJVmR6N8tw9SgiYj), how far its bar runs, and whether it
    is over (red). No words: "overspent" and "all spent" went with it."""

    # What there was to spend (assigned plus what was carried in), never below zero; none when nothing is assigned,
    # spent or left.
    of: Decimal | None
    percent: int
    over: bool


def reading(line: BudgetLine) -> Reading:
    total = line.activity + line.available
    if line.assigned or line.available or line.activity:
        of: Decimal | None = max(total, ZERO)
    else:
        of = None
    over = line.available < 0
    percent = 100 if over else (int(round(line.activity / total * 100, 0)) if total > 0 else 0)
    return Reading(of, percent, over)
