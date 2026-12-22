"""The budget ledger (docs/developer/reference/budget.md): `envelopes`, `moves` and `legs`, in the same books as the
financial ledger's accounts, transactions and postings.

An envelope is to the budget what an account is to the books. Every change is a move of money between envelopes, and its
legs say what left each one and what reached it: they add up to zero. Three envelopes are finode's own, one of each per
book: **Unallocated** holds the money not in any of the person's envelopes yet, and **Inflow** and **Outflow** (never
shown) stand for everything outside the budget, so money coming in or going out has another side too.

No category ever picks an envelope (the owner's rule, 2026-12-19: two unrelated things).
"""

from datetime import date as Date
from decimal import Decimal
from uuid import UUID, uuid4

from sqlalchemy import CheckConstraint, ForeignKeyConstraint, Index, UniqueConstraint, text
from sqlmodel import Field

from .utils import Amount, TimestampMixin

INFLOW, UNALLOCATED, OUTFLOW = "inflow", "unallocated", "outflow"
# The envelopes finode makes with every book: key, name, icon, note.
SYSTEM_ENVELOPES: tuple[tuple[str, str, str, str], ...] = (
    (INFLOW, "Inflow", "hand-coins", "Money that came into the budget"),
    (UNALLOCATED, "Unallocated", "wallet", "Money not in an envelope yet"),
    (OUTFLOW, "Outflow", "receipt", "Money that left the budget"),
)


class Envelope(TimestampMixin, table=True):
    """An envelope: a name, an icon and a colour, and a balance worked out from its legs."""

    __tablename__ = "envelopes"
    __table_args__ = (
        CheckConstraint(
            "system_key IS NULL OR system_key IN ('inflow', 'unallocated', 'outflow')", name="ck_envelopes_system_key"
        ),
        # One Inflow, one Unallocated and one Outflow per book.
        Index(
            "uq_envelopes_book_system_key",
            "book_id",
            "system_key",
            unique=True,
            sqlite_where=text("system_key IS NOT NULL"),
            postgresql_where=text("system_key IS NOT NULL"),
        ),
        ForeignKeyConstraint(["book_id", "user_id"], ["books.id", "books.user_id"], name="fk_envelopes_book"),
        UniqueConstraint("id", "book_id", name="uq_envelopes_id_book"),  # what a leg's key points at
    )

    id: UUID = Field(default_factory=uuid4, primary_key=True)
    user_id: UUID = Field(index=True, foreign_key="auth.users.id")
    book_id: UUID = Field(index=True)
    name: str = Field(max_length=40)
    details: str | None = Field(default=None, max_length=200)
    # One of finode's icons (finode/category_icons.py), as a category's.
    icon: str = Field(max_length=40)
    # A tile colour the person picked (finode/category_icons.TINTS); none for the colour its icon takes.
    tint: str | None = Field(default=None, max_length=12)
    # The day it was closed: no longer offered, history kept.
    closed_on: Date | None = Field(default=None)
    # Set on finode's own three (SYSTEM_ENVELOPES): never renamed, closed, deleted or listed with the person's.
    system_key: str | None = Field(default=None, max_length=20)


class Move(TimestampMixin, table=True):
    """Money moving between envelopes on a day. One the person made (a fill, a move, a take-back) stands alone; one that
    an entry caused by taking money into or out of the budget names it, is dated as it is, and is written, changed and
    deleted with it (TransactionRepository), at most one for each entry."""

    __tablename__ = "moves"
    __table_args__ = (
        ForeignKeyConstraint(["book_id", "user_id"], ["books.id", "books.user_id"], name="fk_moves_book"),
        ForeignKeyConstraint(
            ["transaction_id", "book_id"], ["transactions.id", "transactions.book_id"], name="fk_moves_transaction_book"
        ),
        UniqueConstraint("id", "book_id", name="uq_moves_id_book"),  # what a leg's key points at
        Index("uq_moves_transaction", "transaction_id", unique=True),
    )

    id: UUID = Field(default_factory=uuid4, primary_key=True)
    user_id: UUID = Field(index=True, foreign_key="auth.users.id")
    book_id: UUID = Field(index=True)
    date: Date
    transaction_id: UUID | None = Field(default=None)
    note: str | None = Field(default=None, max_length=200)


class Leg(TimestampMixin, table=True):
    """What a move did to one envelope: above zero money reached it, below zero money left it. A move's legs add up to
    zero, and it has one leg for each envelope it touches."""

    __tablename__ = "legs"
    __table_args__ = (
        CheckConstraint("amount <> 0", name="ck_legs_not_zero"),
        ForeignKeyConstraint(["move_id", "book_id"], ["moves.id", "moves.book_id"], name="fk_legs_move_book"),
        ForeignKeyConstraint(
            ["envelope_id", "book_id"], ["envelopes.id", "envelopes.book_id"], name="fk_legs_envelope_book"
        ),
        UniqueConstraint("move_id", "envelope_id", name="uq_legs_move_envelope"),
    )

    id: UUID = Field(default_factory=uuid4, primary_key=True)
    user_id: UUID = Field(index=True, foreign_key="auth.users.id")
    book_id: UUID
    move_id: UUID
    envelope_id: UUID = Field(index=True)
    amount: Decimal = Field(sa_type=Amount())
