"""Recurring transactions: the rule, how often it runs, and the rows of a split rule."""

from datetime import date as Date
from decimal import Decimal
from typing import TYPE_CHECKING
from uuid import UUID, uuid4

import sqlalchemy as sa
from sqlalchemy import JSON, CheckConstraint, Column, text
from sqlalchemy.orm import column_property
from sqlmodel import Field, col

from .category import line_category
from .utils import Amount, TimestampMixin


class Frequency:
    DAILY = "daily"
    WEEKLY = "weekly"
    MONTHLY = "monthly"
    YEARLY = "yearly"

    ALL = (DAILY, WEEKLY, MONTHLY, YEARLY)


class RecurringTransaction(TimestampMixin, table=True):
    """A rule that records the same money movement every so often (rent, salary, a subscription).

    It is the "simple" form of a transaction: `amount` leaves `from_account` and arrives in
    `to_account`, or a split across
    several accounts (`recurring_postings`).
    """

    __tablename__ = "recurring_transactions"
    __table_args__ = (
        CheckConstraint("frequency IN ('daily', 'weekly', 'monthly', 'yearly')", name="ck_recurring_frequency"),
        CheckConstraint("every >= 1", name="ck_recurring_every"),
    )

    id: UUID = Field(default_factory=uuid4, primary_key=True)
    user_id: UUID = Field(index=True, foreign_key="auth.users.id")
    # A simple rule has from_account, to_account and amount; a split rule has none of them but
    # `recurring_postings` instead.
    from_account_id: UUID | None = Field(default=None, foreign_key="accounts.id")
    to_account_id: UUID | None = Field(default=None, foreign_key="accounts.id")
    amount: Decimal | None = Field(default=None, sa_type=Amount())
    payee: str | None = Field(default=None, max_length=40)
    comment: str | None = Field(default=None, max_length=200)
    # The tags every entry this rule records gets (names in their one form, lower case).
    tags: list[str] = Field(default_factory=list, sa_column=Column(JSON, nullable=False, server_default=text("'[]'")))
    frequency: str = Field(max_length=10)
    # "Every 2 weeks": the number of days, weeks, months or years between occurrences.
    every: int = Field(default=1)
    # Occurrences are start_date, then every `every` units after it (a monthly rule on the 31st
    # falls on the last day of shorter months).
    start_date: Date
    end_date: Date | None = Field(default=None)
    # The next occurrence that has not been recorded yet, and the last one that was.
    next_date: Date
    last_date: Date | None = Field(default=None)
    # The occurrence the person skipped most recently: nothing was recorded for it, and it stays skipped when the rule is edited.
    skipped_date: Date | None = Field(default=None)
    active: bool = Field(default=True)
    # Why the latest attempt to record it failed (an account that can no longer be posted to, say).
    last_error: str | None = Field(default=None, max_length=300)

    if TYPE_CHECKING:
        # The category a simple rule's entries go on (see below): read only.
        @property
        def category_id(self) -> UUID | None: ...


class RecurringPosting(TimestampMixin, table=True):
    """One row of a split recurring transaction: an account, a side and an amount, exactly as a transaction's posting."""

    __tablename__ = "recurring_postings"
    __table_args__ = (
        CheckConstraint("side IN ('debit', 'credit')", name="ck_recurring_postings_side"),
        CheckConstraint("amount > 0", name="ck_recurring_postings_amount"),
    )

    id: UUID = Field(default_factory=uuid4, primary_key=True)
    user_id: UUID = Field(index=True, foreign_key="auth.users.id")
    recurring_id: UUID = Field(index=True, foreign_key="recurring_transactions.id")
    account_id: UUID = Field(foreign_key="accounts.id")
    side: str = Field(max_length=6)
    amount: Decimal = Field(sa_type=Amount())
    position: int = Field(default=0)

    if TYPE_CHECKING:
        # The category the row is on (see below): read only.
        @property
        def category_id(self) -> UUID | None: ...


# The category a rule's entries go on, worked out from its accounts as a posting's is (models/category.line_category):
# a simple rule's to account, else its from account (income); a row's own account. Never written.
RecurringTransaction.category_id = column_property(  # pyrefly: ignore[bad-assignment]  # mapped after the class
    sa.func.coalesce(
        line_category(col(RecurringTransaction.to_account_id)),
        line_category(col(RecurringTransaction.from_account_id)),
    )
)
RecurringPosting.category_id = column_property(line_category(col(RecurringPosting.account_id)))  # pyrefly: ignore[bad-assignment]  # mapped after the class
