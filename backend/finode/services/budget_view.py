"""What the Budgets page shows: the month's categories as one ranked list with a bar each and how each row reads. The
finode app's views (/api/views/budget) read from here."""

from __future__ import annotations

import calendar
from dataclasses import dataclass
from datetime import date
from decimal import Decimal

from ..clock import month_progress
from ..schemas.budget import BudgetLine, BudgetRead
from .budget import BudgetService, month_start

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


def by_assigned(lines: list[BudgetLine]) -> list[BudgetLine]:
    """Biggest budget first, then by name."""
    return sorted(lines, key=lambda ln: (-ln.assigned, ln.name.lower()))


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


@dataclass
class Row:
    line: BudgetLine
    reading: Reading


@dataclass
class BudgetPage:
    budget: BudgetRead
    month: date
    rows: list[Row]
    # A short welcome until the first amount is assigned.
    show_intro: bool
    # More spent than there was to spend in all the categories together.
    overspent: Decimal
    is_current: bool
    # Only the current month has a "today": the tick on the bars shows how far through it we are.
    pace: int | None

    @property
    def month_name(self) -> str:
        return f"{calendar.month_name[self.month.month]} {self.month.year}"


def budget_page(budget: BudgetService, month: date) -> BudgetPage:
    data = budget.view(month)
    current = data.month == month_start(None)
    return BudgetPage(
        budget=data,
        month=data.month,
        rows=[Row(ln, reading(ln)) for ln in by_assigned(data.lines)],
        show_intro=not budget.started(),
        overspent=-data.available if data.available < 0 else ZERO,
        is_current=current,
        pace=month_progress() if current else None,
    )
