"""The dates of a card's bill: pure calendar arithmetic, like services/ledger/splits.py (no database, no clock).

A card closes a bill on its *statement day* each month and wants it paid by its *due day*. Day 31 means the last day of a
shorter month. The due day follows the statement: when it is later in the month than the statement day it falls in the
same month, otherwise (a statement on the 22nd, due on the 15th) in the next one.
"""

import calendar
from datetime import date, timedelta
from decimal import ROUND_CEILING, ROUND_HALF_UP, Decimal

# A bill is "due soon" (amber on the card's page, a reminder in the bell) this many days before its due date.
DUE_SOON_DAYS = 5


def _on(year: int, month: int, day: int) -> date:
    """The day of a month, or its last day when the month is shorter."""
    return date(year, month, min(day, calendar.monthrange(year, month)[1]))


def _shift(year: int, month: int, months: int) -> tuple[int, int]:
    index = year * 12 + (month - 1) + months
    return index // 12, index % 12 + 1


def last_statement(statement_day: int, today: date) -> date:
    """The most recent statement date on or before `today`."""
    this_month = _on(today.year, today.month, statement_day)
    if this_month <= today:
        return this_month
    year, month = _shift(today.year, today.month, -1)
    return _on(year, month, statement_day)


def next_statement(statement_day: int, today: date) -> date:
    """The first statement date after `today`."""
    last = last_statement(statement_day, today)
    year, month = _shift(last.year, last.month, 1)
    return _on(year, month, statement_day)


def cycle_end(statement_day: int, day: date) -> date:
    """The statement date that closes the billing cycle `day` falls in: `day` itself on a statement day (a statement
    closes at the end of its day), else the next one. A cycle is named by this date."""
    last = last_statement(statement_day, day)
    return day if last == day else next_statement(statement_day, day)


def cycle_start(statement_day: int, end: date) -> date:
    """The first day of the cycle the statement of `end` closes: the day after the statement before it."""
    return last_statement(statement_day, end - timedelta(days=1)) + timedelta(days=1)


def due_date(statement: date, statement_day: int, due_day: int) -> date:
    """When the bill closed on `statement` must be paid."""
    months = 0 if due_day > statement_day else 1
    year, month = _shift(statement.year, statement.month, months)
    return _on(year, month, due_day)


def round_bill(amount: Decimal, rule: str) -> Decimal:
    """What a bank bills for `amount`: as it is ("none"), to the nearest whole unit of the currency ("nearest", halves
    up) or up to the next whole unit ("up")."""
    if rule == "nearest":
        return amount.quantize(Decimal(1), rounding=ROUND_HALF_UP) + Decimal("0.00")
    if rule == "up":
        return amount.quantize(Decimal(1), rounding=ROUND_CEILING) + Decimal("0.00")
    return amount
