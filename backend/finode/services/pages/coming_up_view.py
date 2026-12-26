"""What the Coming up list shows: what is coming up for the budget (services/budget/coming_up.py) by day, each row with its
title and quiet second line, and a day's total when it adds up. The finode app's view (/api/views/coming-up) reads
from here."""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import date
from decimal import Decimal

from ...schemas.coming_up import ComingUpItem, ComingUpRead
from ..budget.coming_up import ComingUpService
from ..ledger.account import AccountService
from ..ledger.category import CategoryService
from .transaction_rows import AccountIndex, LinePart, RowKind, row_line


@dataclass
class ComingRow:
    item: ComingUpItem
    title: str
    line: list[LinePart]
    # The icon the row leads with (services/ledger/row_icon.py).
    icon: str = "arrow-left-right"
    # Spending, earning or a move between accounts: the figure's sign ("−", "+", none).
    kind: RowKind = "transfer"
    # The colour picked for the category it leads with; None: the icon's own.
    tint: str | None = None


@dataclass
class ComingDay:
    date: date
    rows: list[ComingRow] = field(default_factory=list)
    # What the day comes to, only when every row goes one way and there is more than one.
    total: Decimal | None = None


@dataclass
class ComingDays:
    data: ComingUpRead
    days: list[ComingDay]


def coming_days(
    service: ComingUpService, accounts: AccountService, categories: CategoryService, through: date | None = None
) -> ComingDays:
    data = service.view(through)
    index = AccountIndex.build(accounts.list(), categories.list(include_closed=True))

    def row(item: ComingUpItem) -> ComingRow:
        unnamed, line = row_line(index, list(item.debits), list(item.credits), payee=bool(item.payee))
        kind: RowKind = (
            "expense"
            if any(index.roots.get(d.account_id) == "Expenses" for d in item.debits)
            else "income"
            if item.income
            else "transfer"
        )
        return ComingRow(
            kind=kind,
            item=item,
            title=item.payee or unnamed,
            line=line,
            icon=index.icon([*item.debits, *item.credits], [line.account_id for line in item.debits]),
            tint=index.tint([*item.debits, *item.credits]),
        )

    days: list[ComingDay] = []
    for item in data.items:
        if not days or days[-1].date != item.date:
            days.append(ComingDay(item.date))
        days[-1].rows.append(row(item))
    for day in days:
        one_way = len({r.item.income for r in day.rows}) == 1
        if one_way and len(day.rows) > 1:
            day.total = sum((r.item.amount for r in day.rows), Decimal(0))
    return ComingDays(data, days)
