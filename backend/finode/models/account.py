"""The accounts table: the places money is kept or owed, under five roots per person: root › type › account under
Assets and Liabilities (the types are parent accounts), straight under the root otherwise."""

from datetime import date as Date
from uuid import UUID, uuid4

from pydantic import field_validator
from sqlalchemy import CheckConstraint, ForeignKeyConstraint, Index, UniqueConstraint, false, text
from sqlmodel import Field

from .utils import TimestampMixin

# The types whose money is budgeted (Cash and Credit, a person's accounts of those types included); the others are recorded
# and count towards what a person owns, never the budget. What crosses this edge is what the budget ledger records
# (models/envelope.py). services/ledger/account_types.py has the rest about types.
CREDIT_KEY = "liabilities.cards"
BUDGET_KEYS: frozenset[str] = frozenset({"assets.cash", CREDIT_KEY})
# The system account under Equity that opening balances and adjustments are posted against.
OPENING_BALANCES_ACCOUNT_NAME = "Opening Balances"


class Account(TimestampMixin, table=True):
    __tablename__ = "accounts"
    __table_args__ = (
        Index(
            "uq_accounts_book_root_name",
            "book_id",
            "name",
            unique=True,
            sqlite_where=text("parent_id IS NULL"),
            postgresql_where=text("parent_id IS NULL"),
        ),
        # Which type an account is (services/ledger/account_types.py TYPE_KEYS); NULL for a root, a type's parent, a category
        # and Opening Balances.
        CheckConstraint(
            "type IS NULL OR type IN ('assets.cash', 'liabilities.cards', 'assets.investment', 'liabilities.loan')",
            name="ck_accounts_type",
        ),
        # A person has one account of each type (their type says what it stands for: services/people/contact.py).
        CheckConstraint("contact_id IS NULL OR type IS NOT NULL", name="ck_accounts_contact_has_type"),
        Index(
            "uq_accounts_contact_type",
            "contact_id",
            "type",
            unique=True,
            sqlite_where=text("contact_id IS NOT NULL"),
            postgresql_where=text("contact_id IS NOT NULL"),
        ),
        # One parent account of each type per book (services/ledger/account_types.py; AccountService.type_parents).
        Index(
            "uq_accounts_book_system_key",
            "book_id",
            "system_key",
            unique=True,
            sqlite_where=text("system_key IS NOT NULL"),
            postgresql_where=text("system_key IS NOT NULL"),
        ),
        # A book and its accounts belong to the same person, and an account's parent is in the same book.
        ForeignKeyConstraint(["book_id", "user_id"], ["books.id", "books.user_id"], name="fk_accounts_book"),
        ForeignKeyConstraint(
            ["parent_id", "book_id"], ["accounts.id", "accounts.book_id"], name="fk_accounts_parent_book"
        ),
        UniqueConstraint("id", "book_id", name="uq_accounts_id_book"),  # what those keys point at
        # A card's bill days (see services/ledger/cards.py): 1 to 31, both or neither.
        CheckConstraint("statement_day IS NULL OR statement_day BETWEEN 1 AND 31", name="ck_accounts_statement_day"),
        CheckConstraint("due_day IS NULL OR due_day BETWEEN 1 AND 31", name="ck_accounts_due_day"),
        CheckConstraint("(statement_day IS NULL) = (due_day IS NULL)", name="ck_accounts_bill_days_together"),
        CheckConstraint("bill_rounding IN ('none', 'nearest', 'up')", name="ck_accounts_bill_rounding"),
    )

    id: UUID = Field(default_factory=uuid4, primary_key=True)
    user_id: UUID = Field(index=True, foreign_key="auth.users.id")
    book_id: UUID = Field(index=True)
    name: str = Field(max_length=40)
    details: str | None = Field(default=None, max_length=200)
    parent_id: UUID | None = Field(default=None, foreign_key="accounts.id", nullable=True)
    # The day the account was closed: no longer offered or posted to, history kept (see AccountService.close).
    closed_on: Date | None = Field(default=None)
    # A Credit account's day of the month the bank closes a bill and the day it must be paid by.
    statement_day: int | None = Field(default=None)
    due_day: int | None = Field(default=None)
    # How the bank rounds the bill: "none" (to the paisa), "nearest" or "up" (to a whole unit of the currency).
    bill_rounding: str = Field(default="none", max_length=8, sa_column_kwargs={"server_default": "none"})
    # The account's type: assets.cash (Cash), liabilities.cards (Credit), assets.investment (Reserve) or
    # liabilities.loan (Loan). Every account with a type sits under that type's parent (a person's one level further
    # down, under its Contacts); Cash and Credit are part of the budget, Reserve and Loan are not
    # (services/ledger/account_types.in_budget).
    type: str | None = Field(default=None, max_length=40)
    # The person this account stands for (Assets › Cash › Contacts › Anu: what Anu owes you), or none for an account of
    # the owner's own. It follows the contact: only the contact services post to it, rename it or remove it.
    contact_id: UUID | None = Field(default=None, foreign_key="contacts.id", nullable=True)
    # Set on a type's own parent account (its type key) and on the Contacts under it (`<type key>.contacts`): finode makes it; it cannot be renamed, closed, deleted, merged
    # or posted to, and its balance is the sum of the accounts under it.
    system_key: str | None = Field(default=None, max_length=40)
    # Whether the person pinned this account: the Accounts page lists pinned ones again in a row at its top.
    pinned: bool = Field(default=False, sa_column_kwargs={"server_default": false()})
    # Set only on a category (an account one level under Expenses or Income, 2026-12-19): one of finode's category
    # icons (finode/category_icons.py) and a tile colour the person picked (category_icons.TINTS; none for the colour
    # its icon takes).
    icon: str | None = Field(default=None, max_length=40)
    tint: str | None = Field(default=None, max_length=12)

    @field_validator("name")
    @classmethod
    def name_must_not_be_empty(cls, v: str) -> str:
        if not v:
            raise ValueError("name must not be empty!")
        return v
