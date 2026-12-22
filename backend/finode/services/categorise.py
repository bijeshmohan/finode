"""Entries waiting for a category (2026-12-13, the owner's choice): recording an entry and saying what it was for are
two steps, so an expense or an income may be saved with no category. Its line then carries the built-in Uncategorised
(`TransactionRepository._line_categories`), and Budgets lists it here to be filed later, one tap each.

What is waiting: a line labelled with the built-in Uncategorised (spending or earning) of an entry no contact's activity
is built on, a bill shared with people aside: the owner's own share of it is an expense like any other, so it waits, is
filed and is split across categories here too (2026-12-22). Money kept outside the budget has no category at all and
never waits."""

from __future__ import annotations

from dataclasses import dataclass, field
from decimal import Decimal
from uuid import UUID

from ..models.transaction import PostingSide
from ..schemas.category import CategoryKindName, CategoryPart, CategoryPartRead, CategoryRead, CategorySplitRead
from ..schemas.transaction import PostingCreate
from .category import CategoryService
from .transaction import TransactionService
from .transaction_rows import AccountIndex, TransactionRow, list_rows

ZERO = Decimal("0.00")
SHOWN = 50  # how many waiting entries the sheet goes through at a time (newest first)
SUGGESTED = 2  # the categories offered first, from how the payee was filed before

UNCATEGORISED_PREFIX = "uncategorised."
# What a person's activity may be built on and still be categorised here: a bill the owner paid and shared.
SHARED_BILL = ("expense",)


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
            kind: CategoryKindName = kinds[line.category_id] if line.category_id is not None else "expense"
            normal = PostingSide.DEBIT if kind == "expense" else PostingSide.CREDIT
            amounts = by_entry.setdefault(line.transaction_id, {})
            amounts[kind] = amounts.get(kind, Decimal("0.00")) + (line.amount if line.side == normal else -line.amount)
        for owned in self.tr.contact_owned(list(by_entry), but=SHARED_BILL):
            by_entry.pop(owned, None)
        return kinds, by_entry

    def waiting_by_entry(self) -> dict[UUID, tuple[CategoryKindName, Decimal]]:
        """What waits for a category on each entry: its kind and amount (the To sort list)."""
        _, by_entry = self._waiting_lines()
        out: dict[UUID, tuple[CategoryKindName, Decimal]] = {}
        for transaction_id, amounts in by_entry.items():
            kind: CategoryKindName = (
                "expense" if amounts.get("expense", ZERO) != 0 or "income" not in amounts else "income"
            )
            out[transaction_id] = (kind, amounts.get(kind, ZERO))
        return out

    @staticmethod
    def summary_of(waiting: dict[UUID, tuple[CategoryKindName, Decimal]]) -> WaitingSummary:
        """The summary of `waiting_by_entry`'s answer, asking nothing more."""
        found = WaitingSummary(count=len(waiting))
        for kind, amount in waiting.values():
            if kind == "expense":
                found.spent += amount
            else:
                found.earned += amount
        return found

    def summary(self) -> WaitingSummary:
        """How many entries wait for a category and what they add up to (Budgets' card)."""
        _, by_entry = self._waiting_lines()
        found = WaitingSummary(count=len(by_entry))
        for amounts in by_entry.values():
            found.spent += amounts.get("expense", Decimal("0.00"))
            found.earned += amounts.get("income", Decimal("0.00"))
        return found

    def waiting(self, index: AccountIndex) -> WaitingList:
        """The entries that wait for a category, newest first (up to `SHOWN`), each with the categories its payee went
        to before, and every open category of either kind, most used first."""
        kinds, by_entry = self._waiting_lines()
        summary = WaitingSummary(count=len(by_entry))
        for amounts in by_entry.values():
            summary.spent += amounts.get("expense", Decimal("0.00"))
            summary.earned += amounts.get("income", Decimal("0.00"))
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
                "expense" if amounts.get("expense", Decimal("0.00")) != 0 or "income" not in amounts else "income"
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
        activity is built on (other than a bill they share)."""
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
                other = "an income" if "income" in waits else "an expense"
                raise ValueError(f"this entry waits for {other} category: '{category.name}' is not one!")
            raise ValueError("this entry has nothing waiting for a category!")
        if self.tr.owned_by_contacts(transaction_id, but=SHARED_BILL):
            raise ValueError("this entry belongs to a person's income or loan: change it from their page!")
        self.tr.relabel_lines(transaction_id, lines, category_id, self.categories.origin)
        self.categories.db.commit()

    # ---- splitting an entry across categories (2026-12-20) ----------------------------------------------------------

    def _category_lines(self, transaction_id: UUID):
        """The entry's lines and, of them, those on Expenses, Income or a category, with the categories by id."""
        if self.tr.read(transaction_id) is None:
            raise LookupError("transaction not found")
        postings = list(self.tr.postings(transaction_id))
        known = {c.id: c for c in self.categories.cr.list()}
        return postings, [p for p in postings if p.account_id in known], known

    def split(self, transaction_id: UUID) -> CategorySplitRead:
        """How an entry's expense or income is split across categories: each category with its amount, and what still
        waits on the root. An entry with no line on Expenses or Income (a transfer) takes none."""
        _, lines, known = self._category_lines(transaction_id)
        if not lines:
            return CategorySplitRead(
                transaction_id=transaction_id, kind="none", total=ZERO, split=ZERO, left=ZERO, parts=[], editable=False
            )
        kinds = {known[p.account_id].kind for p in lines}
        kind: CategoryKindName = "expense" if "expense" in kinds else "income"
        normal = PostingSide.DEBIT if kind == "expense" else PostingSide.CREDIT
        reason = None
        if len(kinds) > 1 or any(p.side != normal for p in lines):
            reason = "This entry mixes money in and out: change its categories on Edit."
        elif self.tr.owned_by_contacts(transaction_id, but=SHARED_BILL):
            reason = "This is part of what you did with a person: change it from their page."
        amounts: dict[UUID, Decimal] = {}
        for p in lines:
            if known[p.account_id].kind == kind:
                amounts[p.account_id] = amounts.get(p.account_id, ZERO) + (p.amount if p.side == normal else -p.amount)
        total = sum(amounts.values(), ZERO)
        parts = [
            CategoryPartRead(category_id=c.id, name=c.name, icon=c.icon, tint=c.tint, amount=amounts[c.id])
            for c in sorted((known[i] for i in amounts if known[i].system_key is None), key=lambda c: -amounts[c.id])
        ]
        split = sum((part.amount for part in parts), ZERO)
        return CategorySplitRead(
            transaction_id=transaction_id,
            kind=kind,
            total=total,
            split=split,
            left=total - split,
            parts=parts,
            editable=reason is None,
            reason=reason,
        )

    def set_split(self, transaction_id: UUID, parts: list[CategoryPart]) -> CategorySplitRead:
        """Split an entry's expense or income across categories: each part a category of the entry's kind with its
        amount, together at most the whole; the rest stays on the root and waits. `[]` puts it all back on the root.
        The other lines (the accounts) are untouched, so the envelopes and the budget do not move."""
        now = self.split(transaction_id)
        if now.kind == "none":
            raise ValueError("this entry is a transfer: it takes no category!")
        if not now.editable:
            raise ValueError(now.reason or "this entry's categories cannot be changed here!")
        postings, lines, known = self._category_lines(transaction_id)
        seen: set[UUID] = set()
        for part in parts:
            category = known.get(part.category_id)
            if category is None or category.system_key is not None:
                raise ValueError("category not found")
            if category.kind != now.kind:
                other = "an income" if category.kind == "income" else "an expense"
                raise ValueError(
                    f"'{category.name}' is {other} category: this entry needs {'an expense' if now.kind == 'expense' else 'an income'} one!"
                )
            if category.closed_on is not None and category.id not in {p.category_id for p in now.parts}:
                raise ValueError(f"'{category.name}' is closed: restore it first, or choose another!")
            if part.category_id in seen:
                raise ValueError(f"'{category.name}' is in the split twice!")
            seen.add(part.category_id)
            self.categories.accounts.check_places(part.amount)
        split = sum((part.amount for part in parts), ZERO)
        if split > now.total:
            raise ValueError(f"the categories hold {split} but the entry is {now.total}!")
        root = self.categories.cr.roots()[now.kind]
        side = PostingSide.DEBIT if now.kind == "expense" else PostingSide.CREDIT
        posted_on = next((p.posted_on for p in lines if p.posted_on is not None), None)
        kept = [
            PostingCreate(account_id=p.account_id, side=p.side, amount=p.amount, posted_on=p.posted_on)
            for p in postings
            if p.account_id not in known
        ]
        new = [PostingCreate(account_id=x.category_id, side=side, amount=x.amount, posted_on=posted_on) for x in parts]
        if now.total > split:
            new.append(PostingCreate(account_id=root, side=side, amount=now.total - split, posted_on=posted_on))
        self.tr.replace_lines(transaction_id, kept + new, self.categories.origin)
        self.categories.db.commit()
        return self.split(transaction_id)
