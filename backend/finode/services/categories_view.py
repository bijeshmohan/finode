"""What the Categories page and a category's own page show: the categories of one kind (spending or earning) by name,
each with its note and no figures (the Budgets page has them; the owner's choice, 2026-11-30, mock-ups
https://claude.ai/artifact/MeLHp64iAQwr8aXPwteqxx); for one category, its month, its entries and, for a spending one,
its budget that month, set and moved from the page. The finode app's views (/api/views/categories) read from here."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import date
from decimal import Decimal
from uuid import UUID

from ..schemas.budget import BudgetLine
from ..schemas.category import CategoryRead
from .budget import BudgetService
from .category import CategoryService
from .transaction_rows import RegisterRow, category_register_row

# The chips on the Categories page, and the kind each one shows.
TABS = {"expense": "spending", "income": "earning"}
ZERO = Decimal("0.00")


def categories_page(categories: CategoryService, kind: str) -> list[CategoryRead]:
    """The page's rows: the open categories of a kind, by name."""
    return sorted(categories.list(kind), key=lambda c: c.name.lower())


@dataclass
class CategoryPage:
    category: CategoryRead
    # The category's month.
    total: Decimal
    # What was labelled with it, newest first.
    entries: list[RegisterRow]
    # A spending category's line of the month's budget (none for an earning one or one the budget does not list).
    budget: BudgetLine | None

    @property
    def new_transaction_url(self) -> str | None:
        """The "+" in the bar starts an entry for this category and comes back here (a closed one: none)."""
        if self.category.closed_on:
            return None
        return f"/transactions/new?category={self.category.id}&back=/categories/{self.category.id}"


def category_page(
    categories: CategoryService, budget: BudgetService, category: CategoryRead, when: date, end: date
) -> CategoryPage:
    """A category's own page for one month (`end`: its last day counted, today in this month)."""
    entries = [e for e in categories.register(category.id) if when <= e.date <= end]
    earning = category.kind == "earning"
    line = None if earning else next((ln for ln in budget.view(when).lines if ln.category_id == category.id), None)
    return CategoryPage(
        category=category,
        total=sum((e.change for e in entries), ZERO),
        entries=[category_register_row(e, earning) for e in reversed(entries)],
        budget=line,
    )


@dataclass
class CategoryForm:
    category: CategoryRead | None  # the category being edited
    kind: str


def category_form(categories: CategoryService, category_id: UUID | None = None, root: str = "expense") -> CategoryForm:
    """The form for a category: editing one, or a new one (a spending one by default, an earning one from the Earning
    chip). LookupError for a category that is not the person's."""
    if category_id is None:
        return CategoryForm(category=None, kind=TABS.get(root.lower(), "spending"))
    current = categories.read(category_id)
    if current is None:
        raise LookupError("category not found")
    return CategoryForm(category=current, kind=current.kind)
