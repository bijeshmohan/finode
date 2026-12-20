"""Envelopes (docs/developer/categories-and-envelopes.md): accounts outside the ledger, apart from categories.

An envelope holds part of the money in the budget's accounts. Money gets in by dated fills and moves (`envelope_moves`)
and leaves when an entry that takes money out of the budget is split across envelopes (`envelope_spends`). Nothing here
posts to the books, and no category ever picks an envelope (the owner's rule, 2026-12-19: two unrelated things).
"""

from datetime import date as Date
from decimal import Decimal
from uuid import UUID, uuid4

from sqlalchemy import CheckConstraint
from sqlmodel import Field

from .utils import Amount, TimestampMixin


class Envelope(TimestampMixin, table=True):
    """An envelope: a name, an icon and a colour, and a balance worked out from its moves and spends."""

    __tablename__ = "envelopes"

    id: UUID = Field(default_factory=uuid4, primary_key=True)
    user_id: UUID = Field(index=True, foreign_key="auth.users.id")
    name: str = Field(max_length=40)
    details: str | None = Field(default=None, max_length=200)
    # One of finode's icons (finode/category_icons.py), as a category's.
    icon: str = Field(max_length=40)
    # A tile colour the person picked (finode/category_icons.TINTS); none for the colour its icon takes.
    tint: str | None = Field(default=None, max_length=12)
    # The day it was closed: no longer offered, history kept.
    closed_on: Date | None = Field(default=None)


class EnvelopeMove(TimestampMixin, table=True):
    """Money moved on a day: from Unallocated into an envelope (a fill), from one envelope into another, or from an
    envelope back to Unallocated. An empty side is Unallocated; never both, never the same envelope on both."""

    __tablename__ = "envelope_moves"
    __table_args__ = (
        CheckConstraint("amount > 0", name="ck_envelope_moves_positive"),
        CheckConstraint(
            "from_envelope_id IS NOT NULL OR to_envelope_id IS NOT NULL", name="ck_envelope_moves_one_side"
        ),
    )

    id: UUID = Field(default_factory=uuid4, primary_key=True)
    user_id: UUID = Field(index=True, foreign_key="auth.users.id")
    date: Date = Field(index=True)
    from_envelope_id: UUID | None = Field(default=None, foreign_key="envelopes.id", index=True)
    to_envelope_id: UUID | None = Field(default=None, foreign_key="envelopes.id", index=True)
    amount: Decimal = Field(sa_type=Amount())
    note: str | None = Field(default=None, max_length=200)


class EnvelopeSpend(TimestampMixin, table=True):
    """Part of an entry's money that left (or came back into) the budget, out of one envelope.

    Signed: positive is spent from the envelope (the entry took money out of the budget), negative is given back to it
    (a refund into the budget the person named this envelope for). The parts of one entry never add up to more than
    what the entry moved across the budget's edge (services/envelope_split.py)."""

    __tablename__ = "envelope_spends"
    __table_args__ = (CheckConstraint("amount <> 0", name="ck_envelope_spends_not_zero"),)

    id: UUID = Field(default_factory=uuid4, primary_key=True)
    user_id: UUID = Field(index=True, foreign_key="auth.users.id")
    transaction_id: UUID = Field(index=True, foreign_key="transactions.id")
    envelope_id: UUID = Field(index=True, foreign_key="envelopes.id")
    amount: Decimal = Field(sa_type=Amount())
