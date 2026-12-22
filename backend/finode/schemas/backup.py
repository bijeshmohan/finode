"""The full-backup file: everything a user has recorded, in one JSON document (see services/backup.py)."""

from datetime import date as Date
from datetime import datetime
from decimal import Decimal
from uuid import UUID

from pydantic import AliasChoices, BaseModel, Field, field_validator

from ..models.transaction import PostingSide
from .account import AccountType, BillRounding
from .day import Day

FORMAT = "finode-backup"
VERSION = 10
# Files of version 1 (before finode kept one currency) are still read; what they carry beyond that is below.
# Before version 5 a category was an Income or Expenses account: a restore turns those accounts into categories.
# Version 6 adds contacts.
# Version 7: accounts sit straight under their roots with a type (no type accounts), categories are one flat list; a
# restore flattens an older file (services/cash_flow.py, services/flatten.py).
# Version 9: envelopes are their own list, apart from categories, and each entry carries its envelope split; an older
# file's spending categories become envelopes and its split is worked out from its category lines (2026-12-19).
READS = (1, 2, 3, 4, 5, 6, 7, 8, 9, 10)


class BackupProfile(BaseModel):
    first_name: str | None = None
    last_name: str | None = None
    default_currency: str
    # The four account types in the person's order (files from before have none: the starting order).
    account_type_order: list[str] | None = None


class BackupBook(BaseModel):
    """The book the accounts and entries are kept in (everyone has one)."""

    name: str = Field(min_length=1, max_length=40)


class BackupAccount(BaseModel):
    id: UUID
    parent_id: UUID | None = None
    name: str
    details: str | None = None
    # Version 1 only: what the account held. Read to check it is the profile's currency, never written.
    commodity: str | None = Field(default=None, exclude=True)
    # Files from before the four types: whether the account was part of the budget. Read (a restore converts such a
    # file, see services/cash_flow.py), never written: every account of a type is in the budget.
    on_budget: bool | None = Field(default=None, exclude=True)
    closed_on: Day | None = None
    # A card's or loan's bill days (files from before have none).
    statement_day: int | None = Field(default=None, ge=1, le=31)
    due_day: int | None = Field(default=None, ge=1, le=31)
    bill_rounding: BillRounding = "none"
    payment_category_id: UUID | None = Field(
        default=None, exclude=True
    )  # a setting that was removed: read, never written
    # Whether the account is pinned to the top of the Accounts page (older files may carry it too, or leave it out).
    pinned: bool = False
    # Which type the account is (null for a root, Opening Balances, a person's two accounts). The file names its
    # root as its parent; a restore puts it under its type's parent. Files of 2026-11-23 to 2026-12-02 may name a type
    # that folded into Cash (assets.bank, assets.wallet): it is read as Cash.
    type: AccountType | None = None
    # Files from before version 7: set on the four types' own groups (and, earlier still, on Investments and Loans).
    # Read (a restore flattens such a file), never written: there are no type accounts any more.
    system_key: str | None = Field(default=None, exclude=True)
    # Files from before the four types: a group's choice for the accounts made in it. Read, never written.
    new_accounts_in_budget: bool | None = Field(default=None, exclude=True)
    # Version 4 only: the built-in key of the category this Income or Expenses account stood for.
    category_key: str | None = Field(default=None, exclude=True)

    @field_validator("type", mode="before")
    @classmethod
    def folded_types_are_cash(cls, value: object) -> object:
        """Bank Account and Prepaid Wallet folded into Cash on 2026-12-02 (migration c3e5a7b9d1f2)."""
        return "assets.cash" if value in ("assets.bank", "assets.wallet") else value


class BackupCategory(BaseModel):
    """Version 5: what money was for (Groceries, EMI, Salary). Categories are one flat list (version 7). Version 10:
    each is an account under the Expenses or Income root (kept apart in the file, with its icon and colour); a line on
    one names the root as its account and the category, a line on the root alone names none, and the built-in
    Uncategorised is no longer written."""

    id: UUID
    name: str
    # "expense" or "income" (version 10); an older file's "spending" and "earning" are read as those.
    kind: str
    # Files from before version 7: the group a category was in. Read (a restore flattens such a file), never written.
    parent_id: UUID | None = Field(default=None, exclude=True)
    details: str | None = None
    closed_on: Day | None = None
    # Files before version 10: "uncategorised.spending" / "uncategorised.earning" on the built-in ones, whose lines a
    # restore leaves on the root.
    system_key: str | None = None
    # Version 8: one of finode's category icons. An older file's categories restore with the generic tag.
    icon: str | None = None
    # The colour picked for it (category_icons.TINTS); absent or unknown: its icon's own (2026-12-13).
    tint: str | None = None

    @field_validator("kind", mode="before")
    @classmethod
    def older_kind_names(cls, value: object) -> object:
        """Income and Expense categories (2026-12-19) were called earning and spending before version 10."""
        return {"spending": "expense", "earning": "income"}.get(value, value) if isinstance(value, str) else value


class BackupPosting(BaseModel):
    account: UUID
    side: PostingSide
    amount: Decimal
    # What the line was for: a category of the file. Before version 5 this was the id of an Income or Expenses
    # account (the same id the category got), and a line to one of those had none: a restore sorts it out.
    category: UUID | None = None
    # The day the account posts the line, when not the entry's own date (files from before have none).
    posted_on: Day | None = None
    # Version 1 only: the worth in the transaction's currency; must equal the amount.
    value: Decimal | None = Field(default=None, exclude=True)


class BackupEnvelope(BaseModel):
    """Version 9: an envelope (before, a spending category was one, with the same id)."""

    id: UUID
    name: str
    details: str | None = None
    icon: str | None = None
    tint: str | None = None
    closed_on: Day | None = None


class BackupEnvelopePart(BaseModel):
    """Version 9: part of an entry's money that crossed the budget's edge, from (positive) or back into (negative)
    an envelope."""

    envelope: UUID
    amount: Decimal


class BackupTransaction(BaseModel):
    id: UUID
    date: Day
    payee: str | None = None
    comment: str | None = None
    # Version 1 only: the transaction's currency; must be the profile's.
    currency: str | None = Field(default=None, exclude=True)
    created_via: str | None = None
    updated_via: str | None = None
    recurring_id: UUID | None = None
    recurring_date: Day | None = None
    related_id: UUID | None = None
    # The entry's tags. A file before version 3 has none: its notes carry #words, which a restore turns into tags.
    tags: list[str] = Field(default_factory=list)
    source: str | None = None
    external_id: str | None = None
    source_url: str | None = None
    postings: list[BackupPosting]
    # Version 9: its envelope split.
    envelopes: list[BackupEnvelopePart] = Field(default_factory=list)


class BackupRecurringPosting(BaseModel):
    account: UUID
    side: PostingSide
    amount: Decimal
    category: UUID | None = None
    value: Decimal | None = Field(default=None, exclude=True)


class BackupRecurring(BaseModel):
    id: UUID
    from_account: UUID | None = None
    to_account: UUID | None = None
    amount: Decimal | None = None
    category: UUID | None = None
    received_amount: Decimal | None = Field(default=None, exclude=True)
    currency: str | None = Field(default=None, exclude=True)
    postings: list[BackupRecurringPosting] = []
    payee: str | None = None
    comment: str | None = None
    # The tags every entry the rule records gets (a file from before has none).
    tags: list[str] = []
    frequency: str
    every: int = 1
    start_date: Day
    end_date: Day | None = None
    next_date: Day
    last_date: Day | None = None
    skipped_date: Day | None = None
    active: bool = True
    last_error: str | None = None


class BackupAllocation(BaseModel):
    month: Day
    # The category the money was assigned to (called `account_id` before version 5).
    category_id: UUID = Field(validation_alias=AliasChoices("category_id", "account_id"))
    amount: Decimal


class BackupEnvelopeMove(BaseModel):
    """A fill or move of envelopes (since 2026-12-17): an empty side is Unallocated. Before version 9 the sides named
    spending categories (`from_category_id`), whose ids the envelopes kept."""

    date: Day
    from_envelope_id: UUID | None = Field(
        default=None, validation_alias=AliasChoices("from_envelope_id", "from_category_id")
    )
    to_envelope_id: UUID | None = Field(default=None, validation_alias=AliasChoices("to_envelope_id", "to_category_id"))
    amount: Decimal
    note: str | None = None


class BackupContact(BaseModel):
    id: UUID
    name: str
    email: str | None = None
    phone: str | None = None
    notes: str | None = None
    archived_at: datetime | None = None
    # The ids of its two accounts inside the budget (what they owe you, what you owe them), which are in the file's
    # accounts; and the two outside it (since 2026-12-08: a file from before has none).
    receivable_account: UUID
    payable_account: UUID
    receivable_outside_account: UUID | None = None
    payable_outside_account: UUID | None = None


class BackupPartyTransaction(BaseModel):
    contact: UUID
    transaction: UUID
    purpose: str
    direction: str


class BackupObligation(BaseModel):
    id: UUID
    contact: UUID
    # The entry that made it (a loan, a shared expense...).
    transaction: UUID
    source_type: str
    direction: str
    amount: Decimal
    # Owed outside the budget (a file from before 2026-12-08 says nothing: inside).
    outside: bool = False


class BackupSettlement(BaseModel):
    obligation: UUID
    # The entry that cleared (part of) it.
    transaction: UUID
    amount: Decimal


class BackupShare(BaseModel):
    contact: UUID | None = None
    is_self: bool = False
    share_amount: Decimal
    share_value: Decimal | None = None


class BackupContribution(BaseModel):
    contact: UUID | None = None
    is_self: bool = False
    account: UUID | None = None
    amount: Decimal


class BackupSharedExpense(BaseModel):
    id: UUID
    # The entry, once confirmed; a draft has none.
    transaction: UUID | None = None
    description: str
    date: Day
    total_amount: Decimal
    category: UUID | None = None
    split_method: str
    status: str
    shares: list[BackupShare] = []
    contributions: list[BackupContribution] = []


class BackupFile(BaseModel):
    format: str
    version: int
    exported_at: datetime | None = None
    profile: BackupProfile
    # Version 1 only: own assets and prices, which finode no longer keeps (a file that has any is refused).
    commodities: list[dict] = Field(default=[], exclude=True)
    prices: list[dict] = Field(default=[], exclude=True)
    # Files from before 2026-12-22 name no book: a restore keeps the person's own.
    book: BackupBook | None = None
    accounts: list[BackupAccount]
    categories: list[BackupCategory] = []
    contacts: list[BackupContact] = []
    party_transactions: list[BackupPartyTransaction] = []
    obligations: list[BackupObligation] = []
    settlements: list[BackupSettlement] = []
    shared_expenses: list[BackupSharedExpense] = []
    transactions: list[BackupTransaction] = []
    recurring: list[BackupRecurring] = []
    allocations: list[BackupAllocation] = []
    envelopes: list[BackupEnvelope] = []
    envelope_moves: list[BackupEnvelopeMove] = []


class RestoreSummary(BaseModel):
    """What a restore will do (or did); errors mean nothing is saved."""

    errors: list[str] = Field(default_factory=list)
    accounts: int = 0
    categories: int = 0
    contacts: int = 0
    shared_expenses: int = 0
    transactions: int = 0
    recurring: int = 0
    allocations: int = 0
    envelopes: int = 0
    envelope_moves: int = 0
    tags: int = 0
    date_from: Date | None = None
    date_to: Date | None = None
