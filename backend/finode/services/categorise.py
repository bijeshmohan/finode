"""Entries waiting for a category (2026-12-13, the owner's choice): recording an entry and saying what it was for are
two steps, so an expense or an income may be saved with no category. Its line then carries the built-in Uncategorised
(`TransactionRepository._line_categories`), and Budgets lists it here to be filed later, one tap each.

What is waiting: a line labelled with the built-in Uncategorised (spending or earning) of an entry no contact's activity
is built on (a shared bill keeps the category its record says). Money kept outside the budget has no category at all and
never waits."""

from __future__ import annotations

from dataclasses import dataclass, field
from decimal import Decimal
from uuid import UUID

from ..models.transaction import PostingSide
from ..schemas.category import CategoryKindName, CategoryRead
from .category import CategoryService
from .transaction import TransactionService
from .transaction_rows import AccountIndex, TransactionRow, list_rows

SHOWN = 50  # how many waiting entries the sheet goes through at a time (newest first)
SUGGESTED = 2  # the categories offered first, from how the payee was filed before

UNCATEGORISED_PREFIX = "uncategorised."


def waiting_categories(categories: list[CategoryRead]) -> dict[UUID, CategoryKindName]:
    """The built-in Uncategorised categories the person has, each with its kind."""
    return {c.id: c.kind for c in categories if (c.system_key or "").startswith(UNCATEGORISED_PREFIX)}


@dataclass
class Waiting:
    row: TransactionRow
    # spending or earning: the kind of category it waits for
    kind: CategoryKindName
    # What waits for a category on this entry (its Uncategorised lines).
    amount: Decimal
    # Categories this payee's entries were filed under before, most used first.
    suggested: list[UUID] = field(default_factory=list)


@dataclass
class WaitingSummary:
    count: int = 0
    spent: Decimal = Decimal("0.00")
    earned: Decimal = Decimal("0.00")


@dataclass
class WaitingList:
    summary: WaitingSummary
    entries: list[Waiting]
    # Every open category a waiting entry could take, most used first.
    categories: list[CategoryRead]


class CategoriseService:
    def __init__(self, transactions: TransactionService, categories: CategoryService):
        self.transactions = transactions
        self.categories = categories
        self.tr = categories.tr

    def _waiting_lines(self) -> tuple[dict[UUID, CategoryKindName], dict[UUID, dict[CategoryKindName, Decimal]]]:
        """The Uncategorised categories and, by entry, what waits on it by kind. Two queries at most."""
        kinds = waiting_categories(self.categories.list(include_closed=True))
        lines = self.tr.postings_for_categories(set(kinds))
        by_entry: dict[UUID, dict[CategoryKindName, Decimal]] = {}
        for line in lines:
            kind: CategoryKindName = kinds[line.category_id] if line.category_id is not None else "spending"
            normal = PostingSide.DEBIT if kind == "spending" else PostingSide.CREDIT
            amounts = by_entry.setdefault(line.transaction_id, {})
            amounts[kind] = amounts.get(kind, Decimal("0.00")) + (line.amount if line.side == normal else -line.amount)
        for owned in self.tr.contact_owned(list(by_entry)):
            by_entry.pop(owned, None)
        return kinds, by_entry

    def summary(self) -> WaitingSummary:
        """How many entries wait for a category and what they add up to (Budgets' card)."""
        _, by_entry = self._waiting_lines()
        found = WaitingSummary(count=len(by_entry))
        for amounts in by_entry.values():
            found.spent += amounts.get("spending", Decimal("0.00"))
            found.earned += amounts.get("earning", Decimal("0.00"))
        return found

    def waiting(self, index: AccountIndex) -> WaitingList:
        """The entries that wait for a category, newest first (up to `SHOWN`), each with the categories its payee went
        to before, and every open category of either kind, most used first."""
        kinds, by_entry = self._waiting_lines()
        summary = WaitingSummary(count=len(by_entry))
        for amounts in by_entry.values():
            summary.spent += amounts.get("spending", Decimal("0.00"))
            summary.earned += amounts.get("earning", Decimal("0.00"))
        loaded = self.transactions.read_many(list(by_entry))
        newest = sorted(loaded.values(), key=lambda t: (t.date, t.created), reverse=True)[:SHOWN]
        rows = list_rows(newest, index, self.transactions)
        payees = self.tr.payee_categories([t.payee or "" for t in newest], set(kinds))
        everything = [c for c in self.categories.list() if c.system_key is None and c.closed_on is None]
        kind_of = {c.id: c.kind for c in everything}
        entries = []
        for row in rows:
            amounts = by_entry[row.transaction.id]
            kind: CategoryKindName = (
                "spending" if amounts.get("spending", Decimal("0.00")) != 0 or "earning" not in amounts else "earning"
            )
            uses = payees.get((row.transaction.payee or "").strip().lower(), [])
            suggested = [c for c, _ in uses if kind_of.get(c) == kind][:SUGGESTED]
            entries.append(Waiting(row=row, kind=kind, amount=amounts[kind], suggested=suggested))
        uses = self.tr.category_uses()
        everything.sort(key=lambda c: (-uses.get(c.id, 0), c.name.casefold()))
        return WaitingList(summary=summary, entries=entries, categories=everything)

    def file(self, transaction_id: UUID, category_id: UUID) -> None:
        """Give an entry's waiting lines of the category's kind that category. Refused: an entry that is not the
        person's or waits for nothing of that kind, a category that is closed or built in, and an entry a contact's
        activity is built on (its record says the category)."""
        category = self.categories.read(category_id)
        if category is None:
            raise ValueError("category not found")
        if category.system_key is not None:
            raise ValueError(f"'{category.name}' is built in: choose one of your own categories!")
        if category.closed_on is not None:
            raise ValueError(f"'{category.name}' is closed: restore it first, or choose another!")
        if self.tr.read(transaction_id) is None:
            raise ValueError("transaction not found")
        kinds = waiting_categories(self.categories.list(include_closed=True))
        postings = self.tr.postings(transaction_id)
        waits = {kinds[p.category_id] for p in postings if p.category_id in kinds}
        lines = [p.id for p in postings if p.category_id is not None and kinds.get(p.category_id) == category.kind]
        if not lines:
            if waits:
                other = "an earning" if "earning" in waits else "a spending"
                raise ValueError(f"this entry waits for {other} category: '{category.name}' is not one!")
            raise ValueError("this entry has nothing waiting for a category!")
        if self.tr.owned_by_contacts(transaction_id):
            raise ValueError("this entry belongs to a person's bill or loan: change it from their page!")
        self.tr.relabel_lines(transaction_id, lines, category_id, self.categories.origin)
        self.categories.db.commit()
