"""Income and Expense categories: what money was for (Groceries, Rent, Salary).

A category is an account one level under the Expenses or Income root (2026-12-19,
docs/developer/categories-and-envelopes.md); a line on it is categorised, a line on the root itself waits (read as
Uncategorised). Categories are one flat list under each root: a name is unique under its root (capitals aside)."""

import builtins
from datetime import date
from decimal import Decimal
from uuid import UUID

from ..clock import local_today
from ..config import settings
from ..limits import ensure_room
from ..models.transaction import PostingSide
from ..repositories import CategoryRepository
from ..repositories.category import Category
from ..repositories.recurring import RecurringRepository
from ..repositories.shared_expense import SharedExpenseRepository
from ..schemas.account import RegisterEntry
from ..schemas.category import (
    CategoryCreate,
    CategoryDeleteResult,
    CategoryMergeResult,
    CategoryRead,
    CategoryUpdate,
)
from .account import GROUP_POSTING_ROOT_NAMES, AccountService


class CategoryInUseError(ValueError):
    """A category cannot be removed or closed because something still depends on it."""


class CategoryService:
    def __init__(self, accounts: AccountService, cr: CategoryRepository | None = None):
        self.accounts = accounts
        self.ar = accounts.ar
        self.tr = accounts.tr
        self.cr = cr or CategoryRepository(self.ar.db, self.ar.uid)
        self.origin = self.ar.origin
        self.db = self.ar.db
        self.uid = self.ar.uid

    # ---- reading -----------------------------------------------------------------------------------

    @staticmethod
    def _to_read(category: Category) -> CategoryRead:
        return CategoryRead(
            id=category.id,
            name=category.name,
            kind="expense" if category.kind == "expense" else "income",
            icon=category.icon,
            tint=category.tint,
            details=category.details,
            closed_on=category.closed_on,
            system_key=category.system_key,
        )

    def list(self, kind: str | None = None, include_closed: bool = False) -> builtins.list[CategoryRead]:
        return sorted(
            (
                self._to_read(c)
                for c in self.cr.list()
                if (kind is None or c.kind == kind) and (include_closed or c.closed_on is None)
            ),
            key=lambda c: (c.kind != "income", c.name.lower()),
        )

    def read(self, category_id: UUID) -> CategoryRead | None:
        category = self.cr.read(category_id)
        return self._to_read(category) if category is not None else None

    def _get(self, category_id: UUID) -> Category:
        category = self.cr.read(category_id)
        if category is None:
            raise ValueError(f"category '{category_id}' not found!")
        return category

    def _read(self, category_id: UUID) -> CategoryRead:
        read = self.read(category_id)
        if read is None:
            raise RuntimeError(f"category '{category_id}' should exist!")
        return read

    # ---- rules -------------------------------------------------------------------------------------

    def _check_name_free(self, name: str, kind: str, exclude: UUID | None = None) -> None:
        wanted = name.casefold()
        for other in self.cr.list():
            if other.kind == kind and other.id != exclude and other.name.casefold() == wanted:
                raise ValueError(f"you already have a category called '{other.name}'!")

    # ---- changing ----------------------------------------------------------------------------------

    def create(self, data: CategoryCreate) -> CategoryRead:
        ensure_room(len(self.cr.list()), settings.max_categories, "categories")
        self._check_name_free(data.name, data.kind)
        self.accounts.ensure_roots()
        made = self.cr.add(data.name, data.kind, data.icon, data.tint, data.details)
        self.db.commit()
        return self._read(made.id)

    def update(self, category_id: UUID, data: CategoryUpdate) -> CategoryRead:
        """Rename it, change its note, its icon or its colour. The built-in Uncategorised keeps its icon and colour."""
        category = self._get(category_id)
        if category.system_key is not None:
            if data.icon is not None and data.icon != category.icon:
                raise ValueError("the built-in Uncategorised keeps its icon")
            if "tint" in data.model_fields_set and data.tint != category.tint:
                raise ValueError("the built-in Uncategorised keeps its colour")
            if (data.name is not None and data.name != category.name) or "details" in data.model_fields_set:
                raise ValueError("the built-in Uncategorised cannot be renamed")
            return self._read(category_id)
        account = self.cr.account(category_id)
        if data.icon is not None:
            account.icon = data.icon
        name = data.name if "name" in data.model_fields_set and data.name is not None else account.name
        if name != account.name:
            self._check_name_free(name, category.kind, exclude=category_id)
        account.name = name
        if "details" in data.model_fields_set:
            account.details = data.details
        if "tint" in data.model_fields_set:
            account.tint = data.tint
        self.cr.save(account)
        self.db.commit()
        return self._read(category_id)

    def close(self, category_id: UUID, today: date | None = None) -> CategoryRead:
        """No longer offered, history kept. Refused while a running recurring transaction still records into it."""
        category = self._get(category_id)
        if category.system_key is not None:
            raise CategoryInUseError("the built-in Uncategorised cannot be closed")
        rules = RecurringRepository.active_rules_for_categories(self.db, self.uid, {category.id})
        if rules:
            label = rules[0].payee or "a recurring transaction"
            raise CategoryInUseError(f"'{label}' still records into it: stop that recurring transaction first!")
        if category.closed_on is None:
            self.cr.set_closed([category.id], today or local_today())
        self.db.commit()
        return self._read(category.id)

    def reopen(self, category_id: UUID) -> CategoryRead:
        """Offer it again."""
        category = self._get(category_id)
        self.cr.set_closed([category.id], None)
        self.db.commit()
        return self._read(category_id)

    def _unused(self, category: Category) -> bool:
        return not (
            self.cr.used_by_lines(category.id)
            or RecurringRepository.uses_category(self.db, self.uid, category.id)
            or SharedExpenseRepository(self.db, self.uid).uses_category(category.id)
            or category.system_key is not None
        )

    def delete(self, category_id: UUID) -> CategoryDeleteResult:
        """Remove an unused category for good; one with history (lines, categories
        inside it, a rule or a shared expense) is closed instead, so nothing that was recorded loses its meaning."""
        category = self._get(category_id)
        before = self._read(category_id)
        if not self._unused(category):
            return CategoryDeleteResult(outcome="closed", category=self.close(category_id))
        self.cr.delete(category.id)
        self.db.commit()
        return CategoryDeleteResult(outcome="deleted", category=before)

    def merge(self, source: UUID, target: UUID, dry_run: bool = False) -> CategoryMergeResult:
        """Fold one category into another of the same kind: its lines, recurring rules and shared
        expenses become the target's, and the source is deleted. All or nothing."""
        origin, into = self._get(source), self._get(target)
        if source == target:
            raise ValueError("a category cannot be merged into itself!")
        if origin.system_key is not None or into.system_key is not None:
            raise ValueError("the built-in Uncategorised cannot be merged: merge a category into it instead.")
        if origin.kind != into.kind:
            raise ValueError("an expense category and an income category cannot be merged!")
        if into.closed_on is not None:
            raise ValueError(f"'{into.name}' is closed: reopen it first!")
        transaction_ids = self.tr.labelled(source)
        entries = self.register(source)
        result = CategoryMergeResult(
            dry_run=dry_run,
            merged=not dry_run,
            source=origin.name,
            into=into.name,
            balance_moved=entries[-1].balance if entries else Decimal("0.00"),
            entries_moved=len(transaction_ids),
            plan_months_moved=0,
            recurring_rules_moved=RecurringRepository.rules_for_category(self.db, self.uid, source),
        )
        if dry_run:
            return result
        try:
            self.tr.relabel_category(source, target, self.origin)
            RecurringRepository.repoint_category(self.db, self.uid, source, target)
            SharedExpenseRepository(self.db, self.uid).repoint_category(source, target)
            self.cr.delete(origin.id)
            self.db.commit()
        except Exception:
            self.db.rollback()
            raise
        return result

    def register(self, category_id: UUID) -> builtins.list[RegisterEntry]:
        """The entries that have a line labelled with the category, oldest first. Each one's change is signed by the kind's normal side (spending adds with a debit, earning with a
        credit), so the running balance adds up to what the category came to."""
        category = self._get(category_id)
        ids = {category_id}
        normal = PostingSide.DEBIT if category.kind == "expense" else PostingSide.CREDIT
        lines = self.tr.postings_for_categories(ids)
        changes: dict[UUID, Decimal] = {}
        for line in lines:
            changes[line.transaction_id] = changes.get(line.transaction_id, Decimal("0.00")) + (
                line.amount if line.side == normal else -line.amount
            )
        loaded = self.tr.read_many(builtins.list(changes))
        postings_of = self.tr.postings_for_transactions(builtins.list(changes))
        accounts = {a.id: a for a in self.ar.list()}
        transactions = sorted((loaded[t] for t in changes if t in loaded), key=lambda t: (t.date, t.created))
        related = self.tr.related_refs([t.related_id for t in transactions])
        entries: builtins.list[RegisterEntry] = []
        balance = Decimal("0.00")
        for transaction in transactions:
            balance += changes[transaction.id]
            counters: builtins.list[str] = []
            for posting in postings_of.get(transaction.id, []):
                account = accounts[posting.account_id]
                if AccountService.root_name(account, accounts) in GROUP_POSTING_ROOT_NAMES:
                    continue
                if account.name not in counters:
                    counters.append(account.name)
            entries.append(
                RegisterEntry(
                    transaction_id=transaction.id,
                    date=transaction.date,
                    payee=transaction.payee,
                    comment=transaction.comment,
                    counter_accounts=counters,
                    change=changes[transaction.id],
                    balance=balance,
                    related=related.get(transaction.related_id) if transaction.related_id else None,
                )
            )
        return entries
