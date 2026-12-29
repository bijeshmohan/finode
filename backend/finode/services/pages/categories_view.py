"""What the Categories page and a category's own page show: the categories of one kind (expense or income) by name,
each a name, an icon and a colour, with no figures (the owner's choice, 2026-11-30, mock-ups
https://claude.ai/artifact/MeLHp64iAQwr8aXPwteqxx); for one category, its month and its entries. The finode
app's views (/api/views/categories) read from here."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import date
from decimal import Decimal
from uuid import UUID

from ...schemas.category import CategoryRead
from ..ledger.account import nearest
from ..ledger.category import CategoryService
from .month_bars import MonthBar, month_bars
from .transaction_rows import RegisterRow, category_register_row

# The chips on the Categories page, and the kind each one shows.
TABS = {"expense": "expense", "income": "income"}
ZERO = Decimal("0.00")


def categories_page(categories: CategoryService, kind: str) -> list[CategoryRead]:
    """The page's rows: the open categories of a kind, by name (the root, read as Uncategorised, is not one)."""
    return sorted((c for c in categories.list(kind) if c.system_key is None), key=lambda c: c.name.lower())


@dataclass
class CategoryPage:
    category: CategoryRead
    # The category's month.
    total: Decimal
    # What was labelled with it, newest first.
    entries: list[RegisterRow]
    # For a month with nothing in it: the nearest day, up to today, that has an entry.
    nearest: date | None
    # What each month came to.
    months: list[MonthBar]

    @property
    def new_transaction_url(self) -> str | None:
        """The "+" in the bar starts an entry for this category and comes back here (a closed one: none)."""
        if self.category.closed_on:
            return None
        return f"/transactions/new?category={self.category.id}&back=/categories/{self.category.id}"


def category_page(
    categories: CategoryService, category: CategoryRead, when: date, end: date, today: date
) -> CategoryPage:
    """A category's own page for one month (`end`: its last day counted, today in this month)."""
    register = categories.register(category.id)
    entries = [e for e in register if when <= e.date <= end]
    earning = category.kind == "income"
    return CategoryPage(
        category=category,
        total=sum((e.change for e in entries), ZERO),
        entries=[category_register_row(e, earning) for e in reversed(entries)],
        nearest=nearest((e.date for e in register if e.date <= today), when, end),
        months=month_bars(((e.date, e.change) for e in register), today),
    )


@dataclass
class CategoryForm:
    category: CategoryRead | None  # the category being edited
    kind: str


def category_form(categories: CategoryService, category_id: UUID | None = None, root: str = "expense") -> CategoryForm:
    """The form for a category: editing one, or a new one (a spending one by default, an earning one from the Earning
    chip). LookupError for a category that is not the person's."""
    if category_id is None:
        return CategoryForm(category=None, kind=TABS.get(root.lower(), "expense"))
    current = categories.read(category_id)
    if current is None:
        raise LookupError("category not found")
    return CategoryForm(category=current, kind=current.kind)
