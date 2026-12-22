"""The ledger itself: a transaction (an entry) and its postings, each a debit or a credit to one account."""

from datetime import date as Date
from decimal import Decimal
from enum import StrEnum
from typing import TYPE_CHECKING
from uuid import UUID, uuid4

from pydantic import field_validator
from sqlalchemy import CheckConstraint, ForeignKeyConstraint, Index, UniqueConstraint, text
from sqlalchemy.orm import column_property
from sqlmodel import Field, col

from ..clock import local_today
from .category import line_category
from .utils import Amount, TimestampMixin


class PostingSide(StrEnum):
    DEBIT = "debit"
    CREDIT = "credit"


class Transaction(TimestampMixin, table=True):
    __tablename__ = "transactions"
    # A recurring rule records each of its occurrences once, even if two workers race to do it.
    __table_args__ = (
        Index("uq_transactions_recurring", "recurring_id", "recurring_date", unique=True),
        Index(
            "uq_transactions_reference",
            "user_id",
            "source",
            "external_id",
            unique=True,
            sqlite_where=text("external_id IS NOT NULL"),
            postgresql_where=text("external_id IS NOT NULL"),
        ),
        ForeignKeyConstraint(["book_id", "user_id"], ["books.id", "books.user_id"], name="fk_transactions_book"),
        UniqueConstraint("id", "book_id", name="uq_transactions_id_book"),  # what a posting's key points at
    )

    id: UUID = Field(default_factory=uuid4, primary_key=True)
    user_id: UUID = Field(index=True, foreign_key="auth.users.id")
    book_id: UUID = Field(index=True)
    date: Date = Field(default_factory=local_today)
    payee: str | None = Field(default=None, max_length=40)
    comment: str | None = Field(default=None, max_length=200)
    # Where the transaction was entered and last changed: "web", "api", "import", or
    # "mcp:<token name>" for an AI assistant. None for entries made before this was recorded.
    created_via: str | None = Field(default=None, max_length=60)
    updated_via: str | None = Field(default=None, max_length=60)
    # Set when a recurring rule recorded it: the rule and the occurrence it stands for.
    recurring_id: UUID | None = Field(default=None, foreign_key="recurring_transactions.id", index=True)
    recurring_date: Date | None = Field(default=None)
    # The earlier entry this one belongs with (a refund, a reversal, a cash-back…): just a link, no meaning yet.
    related_id: UUID | None = Field(default=None, foreign_key="transactions.id", index=True)
    # Where the entry came from outside finode (a bank, a mail, a UPI app): a short kind ("gmail", "upi"), the
    # reference that source gave it and a link back. A source's reference is used once per person, so recording the
    # same one again finds the entry instead of making a copy.
    source: str | None = Field(default=None, max_length=40)
    external_id: str | None = Field(default=None, max_length=120)
    source_url: str | None = Field(default=None, max_length=500)


class Posting(TimestampMixin, table=True):
    __tablename__ = "postings"
    # The ledger's own rules, enforced by the database as well as the service.
    __table_args__ = (
        CheckConstraint("amount > 0", name="ck_postings_amount_positive"),
        CheckConstraint("side IN ('DEBIT', 'CREDIT')", name="ck_postings_side"),
        # A line, its entry and its account are in one book.
        ForeignKeyConstraint(
            ["transaction_id", "book_id"],
            ["transactions.id", "transactions.book_id"],
            name="fk_postings_transaction_book",
        ),
        ForeignKeyConstraint(
            ["account_id", "book_id"], ["accounts.id", "accounts.book_id"], name="fk_postings_account_book"
        ),
    )

    id: UUID = Field(default_factory=uuid4, primary_key=True)
    user_id: UUID = Field(index=True, foreign_key="auth.users.id")
    book_id: UUID
    transaction_id: UUID = Field(index=True, foreign_key="transactions.id")
    account_id: UUID = Field(index=True, foreign_key="accounts.id")
    side: PostingSide
    amount: Decimal = Field(sa_type=Amount())
    # The day the account posts this line, when that is not the entry's own date (a card that bills a purchase in a
    # later statement). Never before the entry's date. Only a card's bill reads it; everything else uses the date.
    posted_on: Date | None = Field(default=None)

    if TYPE_CHECKING:
        # The category the line is on (see below): read only.
        @property
        def category_id(self) -> UUID | None: ...

    @field_validator("amount")
    @classmethod
    def amount_must_be_positive(cls, v: Decimal) -> Decimal:
        if v <= 0:
            raise ValueError("amount must be positive")
        return v


# The category a line is on: its account when that is a category or the Expenses or Income root (not yet
# categorised), else none. Worked out by the database from the account (models/category.line_category); a line is
# categorised by moving it to the category's account, never by writing this.
Posting.category_id = column_property(line_category(col(Posting.account_id)))  # pyrefly: ignore[bad-assignment]  # mapped after the class
