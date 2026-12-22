"""Persistence for shared expenses and their shares and contributions, always filtered by the user's id."""

import builtins
from decimal import Decimal
from uuid import UUID

from sqlmodel import Session, col, select, update

from ..models.contact import Payment, Share, Split


class SharedExpenseRepository:
    def __init__(self, db: Session, uid: UUID):
        self.db = db
        self.uid = uid

    def read(self, expense_id: UUID, lock: bool = False) -> Split | None:
        """One expense; `lock` takes a row lock on Postgres so two confirmations of it queue up."""
        statement = select(Split).where(Split.user_id == self.uid, Split.id == expense_id)
        if lock:
            statement = statement.with_for_update()
        return self.db.exec(statement).first()

    def list(self) -> builtins.list[Split]:
        statement = select(Split).where(Split.user_id == self.uid)
        return list(self.db.exec(statement.order_by(col(Split.date).desc(), col(Split.created).desc())))

    def by_transaction(self, transaction_id: UUID) -> Split | None:
        return self.db.exec(
            select(Split).where(Split.user_id == self.uid, Split.transaction_id == transaction_id)
        ).first()

    def shares(self, expense_id: UUID) -> builtins.list[Share]:
        return list(
            self.db.exec(
                select(Share)
                .where(Share.user_id == self.uid, Share.split_id == expense_id)
                .order_by(col(Share.created), col(Share.id))
            )
        )

    def contributions(self, expense_id: UUID) -> builtins.list[Payment]:
        return list(
            self.db.exec(
                select(Payment)
                .where(Payment.user_id == self.uid, Payment.split_id == expense_id)
                .order_by(col(Payment.created), col(Payment.id))
            )
        )

    def shares_for(self, expense_ids: builtins.list[UUID]) -> dict[UUID, builtins.list[Share]]:
        """The shares of many expenses in one query, each list in the order `shares` gives."""
        found: dict[UUID, builtins.list[Share]] = {expense_id: [] for expense_id in expense_ids}
        if not expense_ids:
            return found
        rows = self.db.exec(
            select(Share)
            .where(Share.user_id == self.uid, col(Share.split_id).in_(expense_ids))
            .order_by(col(Share.created), col(Share.id))
        )
        for row in rows:
            found[row.split_id].append(row)
        return found

    def contributions_for(self, expense_ids: builtins.list[UUID]) -> dict[UUID, builtins.list[Payment]]:
        """Who paid for many expenses in one query, each list in the order `contributions` gives."""
        found: dict[UUID, builtins.list[Payment]] = {expense_id: [] for expense_id in expense_ids}
        if not expense_ids:
            return found
        rows = self.db.exec(
            select(Payment)
            .where(Payment.user_id == self.uid, col(Payment.split_id).in_(expense_ids))
            .order_by(col(Payment.created), col(Payment.id))
        )
        for row in rows:
            found[row.split_id].append(row)
        return found

    def shares_of_contact(self, contact_id: UUID) -> dict[UUID, Decimal]:
        """A contact's share of each confirmed expense, by the expense's ledger entry."""
        rows = self.db.exec(
            select(Split.transaction_id, Share.share_amount)
            .join(Share, col(Share.split_id) == col(Split.id))
            .where(
                Split.user_id == self.uid,
                Share.user_id == self.uid,
                Split.status == "confirmed",
                col(Split.transaction_id).is_not(None),
                Share.contact_id == contact_id,
            )
        )
        return {transaction_id: amount for transaction_id, amount in rows if transaction_id is not None}

    def add(self, expense: Split) -> Split:
        self.db.add(expense)
        self.db.flush()
        return expense

    def clear_children(self, expense_id: UUID) -> None:
        for row in (*self.shares(expense_id), *self.contributions(expense_id)):
            self.db.delete(row)
        self.db.flush()

    def delete(self, expense: Split) -> None:
        self.clear_children(expense.id)
        self.db.delete(expense)
        self.db.flush()

    def uses_contact(self, contact_id: UUID) -> bool:
        """Whether any shared expense, draft or confirmed, names the contact."""
        shares = self.db.exec(select(Share.id).where(Share.user_id == self.uid, Share.contact_id == contact_id)).first()
        paid = self.db.exec(
            select(Payment.id).where(Payment.user_id == self.uid, Payment.contact_id == contact_id)
        ).first()
        return shares is not None or paid is not None

    def uses_account(self, account_id: UUID) -> bool:
        """Whether any shared expense, draft or confirmed, was paid from the account."""
        return (
            self.db.exec(
                select(Payment.id).where(Payment.user_id == self.uid, Payment.account_id == account_id)
            ).first()
            is not None
        )

    def repoint_account(self, source: UUID, target: UUID) -> None:
        """What one account paid, another paid (a merge). A bill both paid keeps one row for the two. Nothing is
        committed."""
        rows = list(
            self.db.exec(
                select(Payment).where(Payment.user_id == self.uid, col(Payment.account_id).in_([source, target]))
            )
        )
        kept = {row.split_id: row for row in rows if row.account_id == target}
        for row in rows:
            if row.account_id != source:
                continue
            into = kept.get(row.split_id)
            if into is None:
                row.account_id = target
                self.db.add(row)
            else:
                into.amount += row.amount
                self.db.add(into)
                self.db.delete(row)
        self.db.flush()

    def uses_category(self, category_id: UUID) -> bool:
        """Whether any shared expense, draft or confirmed, puts the owner's share under the category."""
        return (
            self.db.exec(select(Split.id).where(Split.user_id == self.uid, Split.category_id == category_id)).first()
            is not None
        )

    def repoint_category(self, source: UUID, target: UUID) -> None:
        """Every shared expense under one category goes under another (a merge). Nothing is committed."""
        self.db.exec(
            update(Split).where(Split.user_id == self.uid, Split.category_id == source).values(category_id=target)
        )
