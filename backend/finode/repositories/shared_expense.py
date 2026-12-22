"""Persistence for shared expenses and their shares, always filtered by the user's id."""

import builtins
from decimal import Decimal
from uuid import UUID

from sqlmodel import Session, col, select

from ..models.contact import Share, Split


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
        for row in self.shares(expense_id):
            self.db.delete(row)
        self.db.flush()

    def delete(self, expense: Split) -> None:
        self.clear_children(expense.id)
        self.db.delete(expense)
        self.db.flush()

    def uses_contact(self, contact_id: UUID) -> bool:
        """Whether any shared expense, draft or confirmed, names the contact."""
        statement = select(Share.id).where(Share.user_id == self.uid, Share.contact_id == contact_id)
        return self.db.exec(statement).first() is not None
