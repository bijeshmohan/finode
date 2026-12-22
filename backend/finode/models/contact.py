"""People: contacts, the accounts that stand for them, what is owed either way, settlements and shared expenses."""

from datetime import date as date_type
from datetime import datetime
from decimal import Decimal
from uuid import UUID, uuid4

from sqlalchemy import CheckConstraint, DateTime, Index, UniqueConstraint, false, text
from sqlmodel import Field, SQLModel

from .utils import Amount, TimestampMixin, utc_now


class Contact(TimestampMixin, table=True):
    """A person the owner has money dealings with. Not an account: the ledger side is the accounts that
    carry their id (`accounts.contact_id`), one of each type. Archiving hides a contact and keeps everything it did."""

    __tablename__ = "contacts"

    id: UUID = Field(default_factory=uuid4, primary_key=True)
    user_id: UUID = Field(index=True, foreign_key="auth.users.id")
    name: str = Field(max_length=30)
    email: str | None = Field(default=None, max_length=254)
    phone: str | None = Field(default=None, max_length=30)
    notes: str | None = Field(default=None, max_length=500)
    archived_at: datetime | None = Field(default=None, sa_type=DateTime(timezone=True))


class Dealing(SQLModel, table=True):
    """Ties a ledger entry to a contact for the contact's activity (a loan, a gift, a share of an expense, a
    settlement). Entries with a row here belong to the contact services: the generic edit and delete refuse them."""

    __tablename__ = "dealings"
    __table_args__ = (
        UniqueConstraint("contact_id", "transaction_id", name="uq_dealings_contact_transaction"),
        CheckConstraint(
            "purpose IN ('loan', 'borrowing', 'advance', 'gift', 'expense', 'settlement', 'opening', 'netoff', 'income', "
            "'forgiven')",
            name="ck_dealings_purpose",
        ),
        CheckConstraint("direction IN ('sent', 'received')", name="ck_dealings_direction"),
        Index("ix_dealings_user", "user_id"),
        Index("ix_dealings_transaction", "transaction_id"),
    )

    id: UUID = Field(default_factory=uuid4, primary_key=True)
    user_id: UUID = Field(foreign_key="auth.users.id")
    contact_id: UUID = Field(foreign_key="contacts.id")
    transaction_id: UUID = Field(foreign_key="transactions.id")
    purpose: str = Field(max_length=10)
    direction: str = Field(max_length=8)
    created: datetime = Field(default_factory=utc_now, sa_type=DateTime(timezone=True))


class Obligation(SQLModel, table=True):
    """One amount a contact owes the owner (receivable) or the owner owes the contact (payable). It never changes: how
    much is still owed is the amount less the settlements against it. Always made together with its ledger entry."""

    __tablename__ = "obligations"
    __table_args__ = (
        CheckConstraint("original_amount > 0", name="ck_obligations_amount"),
        CheckConstraint("direction IN ('receivable', 'payable')", name="ck_obligations_direction"),
        CheckConstraint(
            "source_type IN ('shared_expense', 'shared_income', 'loan', 'borrowing', 'advance', 'opening')",
            name="ck_obligations_source",
        ),
        Index("ix_obligations_user", "user_id"),
        Index("ix_obligations_contact", "contact_id"),
        Index("ix_obligations_source", "source_transaction_id"),
    )

    id: UUID = Field(default_factory=uuid4, primary_key=True)
    user_id: UUID = Field(foreign_key="auth.users.id")
    contact_id: UUID = Field(foreign_key="contacts.id")
    source_transaction_id: UUID = Field(foreign_key="transactions.id")
    source_type: str = Field(max_length=14)
    direction: str = Field(max_length=10)
    # Whether it is owed outside the budget (on the person's Reserve or Loan account) rather than inside it.
    outside: bool = Field(default=False, sa_column_kwargs={"server_default": false()})
    original_amount: Decimal = Field(sa_type=Amount())
    created: datetime = Field(default_factory=utc_now, sa_type=DateTime(timezone=True))


class Settlement(SQLModel, table=True):
    """Part of a settlement entry that clears (part of) an obligation. An obligation may be cleared by several entries
    and an entry may clear several obligations."""

    __tablename__ = "settlements"
    __table_args__ = (
        UniqueConstraint("obligation_id", "settlement_transaction_id", name="uq_settlements_pair"),
        CheckConstraint("amount > 0", name="ck_settlements_amount"),
        Index("ix_settlements_user", "user_id"),
        Index("ix_settlements_transaction", "settlement_transaction_id"),
    )

    id: UUID = Field(default_factory=uuid4, primary_key=True)
    user_id: UUID = Field(foreign_key="auth.users.id")
    obligation_id: UUID = Field(foreign_key="obligations.id")
    settlement_transaction_id: UUID = Field(foreign_key="transactions.id")
    amount: Decimal = Field(sa_type=Amount())
    created: datetime = Field(default_factory=utc_now, sa_type=DateTime(timezone=True))


class Request(SQLModel, table=True):
    """An idempotency key a client sent with a money-moving request, and the entry it produced: sending the same key
    again returns that entry instead of doing it twice."""

    __tablename__ = "requests"
    __table_args__ = (
        UniqueConstraint("user_id", "key", name="uq_requests_user_key"),
        Index("ix_requests_transaction", "transaction_id"),
    )

    id: UUID = Field(default_factory=uuid4, primary_key=True)
    user_id: UUID = Field(foreign_key="auth.users.id")
    key: str = Field(max_length=100)
    transaction_id: UUID = Field(foreign_key="transactions.id")
    created: datetime = Field(default_factory=utc_now, sa_type=DateTime(timezone=True))


class Split(TimestampMixin, table=True):
    """An expense split with contacts. A draft is only the plan; confirming it records one ledger entry (`transaction_id`)
    and the obligations it leaves. Cancelling removes it all."""

    __tablename__ = "splits"
    __table_args__ = (
        UniqueConstraint("transaction_id", name="uq_splits_transaction"),
        CheckConstraint("total_amount > 0", name="ck_splits_total"),
        CheckConstraint("split_method IN ('equal', 'exact', 'percentage', 'shares')", name="ck_splits_method"),
        CheckConstraint("status IN ('draft', 'confirmed')", name="ck_splits_status"),
        CheckConstraint("(status = 'confirmed') = (transaction_id IS NOT NULL)", name="ck_splits_confirmed_has_entry"),
        Index("ix_splits_user", "user_id"),
    )

    id: UUID = Field(default_factory=uuid4, primary_key=True)
    user_id: UUID = Field(foreign_key="auth.users.id")
    transaction_id: UUID | None = Field(default=None, foreign_key="transactions.id")
    description: str = Field(max_length=40)
    date: date_type
    total_amount: Decimal = Field(sa_type=Amount())
    # The Expense category (an account under Expenses) the owner's own share goes on; none leaves it on the root.
    category_id: UUID | None = Field(default=None, foreign_key="accounts.id")
    split_method: str = Field(max_length=10)
    status: str = Field(default="draft", max_length=9)


class Share(SQLModel, table=True):
    """What one participant is responsible for: the owner (`is_self`) or a contact."""

    __tablename__ = "shares"
    __table_args__ = (
        CheckConstraint(
            "(is_self AND contact_id IS NULL) OR (NOT is_self AND contact_id IS NOT NULL)",
            name="ck_shares_participant",
        ),
        CheckConstraint("share_amount >= 0", name="ck_shares_amount"),
        UniqueConstraint("split_id", "contact_id", name="uq_shares_contact"),
        Index(
            "uq_shares_self",
            "split_id",
            unique=True,
            sqlite_where=text("is_self"),
            postgresql_where=text("is_self"),
        ),
        Index("ix_shares_user", "user_id"),
        Index("ix_shares_split", "split_id"),
    )

    id: UUID = Field(default_factory=uuid4, primary_key=True)
    user_id: UUID = Field(foreign_key="auth.users.id")
    split_id: UUID = Field(foreign_key="splits.id")
    contact_id: UUID | None = Field(default=None, foreign_key="contacts.id")
    is_self: bool = Field(default=False)
    share_amount: Decimal = Field(sa_type=Amount())
    # The percentage, the weight or the amount the share was worked out from (none for an equal split).
    share_value: Decimal | None = Field(default=None, sa_type=Amount())
    created: datetime = Field(default_factory=utc_now, sa_type=DateTime(timezone=True))


class Payment(SQLModel, table=True):
    """What one participant paid towards the expense. The owner's payments name the account they left (one row each); a
    contact's payment is one row and moves nothing in the owner's accounts."""

    __tablename__ = "payments"
    __table_args__ = (
        CheckConstraint(
            "(is_self AND contact_id IS NULL AND account_id IS NOT NULL) "
            "OR (NOT is_self AND contact_id IS NOT NULL AND account_id IS NULL)",
            name="ck_payments_participant",
        ),
        CheckConstraint("amount > 0", name="ck_payments_amount"),
        UniqueConstraint("split_id", "contact_id", name="uq_payments_contact"),
        UniqueConstraint("split_id", "account_id", name="uq_payments_account"),
        Index("ix_payments_user", "user_id"),
        Index("ix_payments_split", "split_id"),
    )

    id: UUID = Field(default_factory=uuid4, primary_key=True)
    user_id: UUID = Field(foreign_key="auth.users.id")
    split_id: UUID = Field(foreign_key="splits.id")
    contact_id: UUID | None = Field(default=None, foreign_key="contacts.id")
    is_self: bool = Field(default=False)
    account_id: UUID | None = Field(default=None, foreign_key="accounts.id")
    amount: Decimal = Field(sa_type=Amount())
    created: datetime = Field(default_factory=utc_now, sa_type=DateTime(timezone=True))
