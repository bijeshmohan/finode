"""What the API takes and returns for accounts: the account, its register, a card's bill, a merge, a balance check."""

import unicodedata
from datetime import date as Date
from datetime import datetime
from decimal import Decimal
from typing import Literal
from uuid import UUID

from pydantic import BaseModel, Field, field_validator, model_validator

from .transaction import RelatedRef


def clean_name(value: str) -> str:
    """An account's name as it will be kept: trimmed, with something visible in it, on one line, without ':' (the path
    separator). Zero-width and other invisible characters do not count as a name."""
    value = value.strip()
    if not value or all(unicodedata.category(c) in ("Cf", "Zs", "Zl", "Zp") for c in value):
        raise ValueError("name must not be empty!")
    if any(unicodedata.category(c) == "Cc" for c in value):
        raise ValueError("name must be on one line, without control characters!")
    if ":" in value:
        raise ValueError("name must not contain ':'!")
    return value


BillRounding = Literal["none", "nearest", "up"]


# The account types (services/ledger/account_types.py TYPE_KEYS).
AccountType = Literal["assets.cash", "liabilities.cards", "assets.investment", "liabilities.loan"]
# What a parent finode makes is for: a type, or the Contacts under it that holds people's accounts
# (services/ledger/account_types.CONTACT_PARENTS).
AccountKey = Literal[
    "assets.cash",
    "liabilities.cards",
    "assets.investment",
    "liabilities.loan",
    "assets.cash.contacts",
    "liabilities.cards.contacts",
    "assets.investment.contacts",
    "liabilities.loan.contacts",
]


class AccountFields(BaseModel):
    name: str = Field(max_length=40)
    details: str | None = Field(default=None, max_length=200)
    # Liability accounts (a card, a loan): the day of the month a bill is closed and the day it is due. Both or neither;
    # 31 means the last day of a shorter month.
    statement_day: int | None = Field(default=None, ge=1, le=31)
    due_day: int | None = Field(default=None, ge=1, le=31)
    # How the bank rounds the bill: to the paisa, to the nearest whole unit, or up to the next one.
    bill_rounding: BillRounding = "none"

    @field_validator("name")
    @classmethod
    def name_must_not_be_empty(cls, v: str) -> str:
        return clean_name(v)

    @model_validator(mode="after")
    def bill_days_come_together(self):
        if (self.statement_day is None) != (self.due_day is None):
            raise ValueError("give both the statement day and the due day, or neither!")
        return self


class AccountBase(AccountFields):
    """An account with its place: the root it sits under and its type (what the repository writes and a read returns)."""

    parent_id: UUID | None = None
    # Which type it is (Cash, Credit, Reserve, Loan), or null for anything else: a root, a type's own parent,
    # Opening Balances. Every account with a type sits under that type's parent (a person's under its Contacts).
    type: AccountType | None = None
    # Set on a type's own parent account (Assets › Cash, Liabilities › Credit) and the Contacts under it: finode makes it,
    # nothing posts to it, and its balance is the sum of the accounts under it.
    system_key: AccountKey | None = None


class AccountCreate(AccountFields):
    # Which type it is: Cash (a bank account, cash, a prepaid wallet), Credit (a credit card), Reserve or Loan. It
    # goes under that type's parent and keeps the type for good; Cash and Credit are in the budget, the other two not.
    type: AccountType
    balance: Decimal = Field(
        default=Decimal("0.00"),
        decimal_places=8,
        max_digits=24,
    )


class AccountRead(AccountBase):
    id: UUID
    balance: Decimal  # a sum: no digit limits, see schemas/budget.py
    # The day it was closed (no more postings; its history stays), or null while it is open.
    closed_on: Date | None = None
    # True when the person pinned the account: it is also listed in the Pinned row at the top of the Accounts page.
    pinned: bool = False
    # True for a person's accounts (under a type's Contacts): they follow the contact and only its page uses them.
    contact_account: bool = False
    created: datetime
    updated: datetime


class AccountUpdate(BaseModel):
    name: str | None = Field(default=None, max_length=40)
    details: str | None = Field(default=None, max_length=200)
    balance: Decimal | None = Field(
        default=None,
        decimal_places=8,
        max_digits=24,
    )
    # Pin an open asset or liability account that is not a group, or unpin one.
    pinned: bool | None = None
    statement_day: int | None = Field(default=None, ge=1, le=31)
    due_day: int | None = Field(default=None, ge=1, le=31)
    bill_rounding: BillRounding | None = None

    @field_validator("name")
    @classmethod
    def name_must_not_be_empty(cls, v: str | None) -> str | None:
        return None if v is None else clean_name(v)


class RegisterEntry(BaseModel):
    transaction_id: UUID
    date: Date
    payee: str | None
    comment: str | None
    counter_accounts: list[str]
    change: Decimal
    balance: Decimal
    # The earlier entry this one is related to (a refund, a reversal), if any.
    related: RelatedRef | None = None
    # The day this account posts the entry, when that is not the entry's own date.
    posted_on: Date | None = None
    # A group's register: the accounts of the group the entry touches (empty on an account's own).
    accounts: list[str] = []
    # The icon the entry's row leads with (services/ledger/row_icon.py).
    icon: str = "arrow-left-right"
    # The colour picked for the category it leads with, if any (services/ledger/row_icon.row_tint).
    tint: str | None = None
    # Whether a line of the entry is spending or earning (its icon then shows the category, so the row's line skips it).
    categorised: bool = False


class CardBill(BaseModel):
    """A card's (or loan's) bill, worked out from its postings and its statement and due days. Nothing is stored."""

    account_id: UUID
    statement_day: int
    due_day: int
    # The latest statement date (the bill closed at the end of that day) and when that bill is due.
    statement_date: Date
    due_date: Date
    next_statement_date: Date
    # Negative once the due date has passed: -2 is two days overdue.
    days_to_due: int
    # What was owed when the bill closed (never below zero), exactly; the bank's figure after its rounding rule is
    # `statement_due`, and `rounded_by` is what the rule added or took off (zero when it rounds nothing).
    statement_balance: Decimal = Field(description="a sum: no digit limits")
    statement_due: Decimal
    rounded_by: Decimal
    # Payments and refunds since the statement, and purchases and charges since.
    paid_since: Decimal
    spent_since: Decimal
    # What is still to pay of that statement: what was due less what was paid since, never below zero.
    bill: Decimal
    # Everything owed today, the statement's bill and what was spent since.
    owed_total: Decimal


class CycleChoice(BaseModel):
    """One of a card's billing cycles as the cycle picker lists it: its days and its figure."""

    start: Date
    end: Date
    current: bool
    # What was spent in the cycle, and what its statement billed (never below zero; null for the current cycle).
    spent: Decimal
    statement_balance: Decimal | None


class CardCycle(BaseModel):
    """One billing cycle of a card: from the day after a statement to the next statement day (`end`, which names it).
    A line belongs to the cycle the card posts it in (its posting date, else its entry's date), as the bill counts it;
    entries dated ahead are not counted. Nothing is stored."""

    start: Date
    end: Date
    # The cycle today falls in: its statement is still to come.
    current: bool
    # The cycle of the latest statement: the one the card's bill is for.
    latest_statement: bool
    # Purchases and charges, and payments and refunds, posted in the cycle.
    spent: Decimal
    paid: Decimal
    # A closed cycle's statement: what was owed when it closed (never below zero), and when it was due. Null for the
    # current cycle.
    statement_balance: Decimal | None
    due_date: Date | None
    # The cycles either side, by their statement dates: null before the card's first line and after the current one.
    previous: Date | None
    next: Date | None
    # Every cycle from the current one back to the card's first line, newest first, for the picker.
    cycles: list[CycleChoice]


class AccountMonth(BaseModel):
    """One month of an account that shows no billing cycle: where it started and ended, and the money that came in and
    went out, by the entries' own dates (entries dated ahead are not counted). Nothing is stored. For what is owed (a
    loan, a card without its bill days) the balances are what was owed, `money_in` what was added to it and `money_out`
    what was repaid."""

    # `YYYY-MM`.
    month: str
    # This month: it ends today.
    current: bool
    # Money owed (Credit, Loan), not held.
    owed: bool
    # The balance before the month's first day, and at its end (today for this month).
    opening: Decimal
    closing: Decimal
    money_in: Decimal
    money_out: Decimal
    # The month after, while it is not one still to come.
    next: str | None


class MergeRequest(BaseModel):
    # The account that takes over everything (this one is merged into it).
    into: UUID


class MergeResult(BaseModel):
    """What merging one account into another did (or, for a dry run, would do)."""

    dry_run: bool
    merged: bool
    source: str
    into: str
    # What the merged account held, now held by the other.
    balance_moved: Decimal
    entries_moved: int


class BalanceCheck(BaseModel):
    """A statement's balance set against the books on the same day (nothing is changed)."""

    account_id: UUID
    path: str
    as_of: Date
    # What the books say on that day (what is owed, for a card or loan), and what the statement says.
    book_balance: Decimal
    statement_balance: Decimal
    # Statement minus books: zero when they agree.
    difference: Decimal
    matches: bool
    # The entries of the last `days` days up to the day, oldest first.
    recent: list[RegisterEntry]
    # Entries in that window that are exactly as large as the difference: the likely extra or missing one.
    same_size_as_difference: list[RegisterEntry]


class ClosedAccount(BaseModel):
    """An account that was closed: the outermost of its closed branch."""

    id: UUID
    name: str
    path: str
    root: str
    closed_on: Date
