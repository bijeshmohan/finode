"""Fills and moves of envelopes: money put into an envelope, taken out of one, or moved between two.

An envelope is a spending category seen as an account outside the ledger (docs/developer/envelopes.md). Its balance
is its fills and moves plus what was spent in it, worked out in services/envelope.py; the books never post to it.
"""

from datetime import date as Date
from decimal import Decimal
from uuid import UUID, uuid4

from sqlalchemy import CheckConstraint
from sqlmodel import Field

from .utils import Amount, TimestampMixin


class EnvelopeMove(TimestampMixin, table=True):
    """Money moved on a day: from Unallocated into an envelope (a fill), from one envelope into another, or from an
    envelope back to Unallocated. An empty side is Unallocated; never both, never the same envelope on both."""

    __tablename__ = "envelope_moves"
    __table_args__ = (
        CheckConstraint("amount > 0", name="ck_envelope_moves_positive"),
        CheckConstraint(
            "from_category_id IS NOT NULL OR to_category_id IS NOT NULL", name="ck_envelope_moves_one_side"
        ),
    )

    id: UUID = Field(default_factory=uuid4, primary_key=True)
    user_id: UUID = Field(index=True, foreign_key="auth.users.id")
    date: Date = Field(index=True)
    from_category_id: UUID | None = Field(default=None, foreign_key="budget_categories.id", index=True)
    to_category_id: UUID | None = Field(default=None, foreign_key="budget_categories.id", index=True)
    amount: Decimal = Field(sa_type=Amount())
    note: str | None = Field(default=None, max_length=200)
