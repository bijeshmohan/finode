"""Persistence for envelopes, their fills and moves, and the parts of entries spent from them; always filtered by the
user's id. What is remembered for the request is forgotten on every flush (repositories/cache.py)."""

import builtins
from datetime import date
from decimal import Decimal
from uuid import UUID

from sqlmodel import Session, col, or_, select

from ..models.envelope import Envelope, EnvelopeMove, EnvelopeSpend
from ..models.transaction import Transaction
from .cache import remembered


class EnvelopeRepository:
    def __init__(self, db: Session, uid: UUID):
        self.db = db
        self.uid = uid

    # ---- envelopes -------------------------------------------------------------------------------

    def envelopes(self) -> builtins.list[Envelope]:
        """Every envelope, closed ones too, A to Z. One query, remembered for the request."""
        statement = select(Envelope).where(Envelope.user_id == self.uid).order_by(Envelope.name)
        return list(remembered(self.db, ("envelopes", self.uid), lambda: self.db.exec(statement).all()))

    def envelope(self, envelope_id: UUID) -> Envelope | None:
        return next((e for e in self.envelopes() if e.id == envelope_id), None)

    def add_envelope(self, envelope: Envelope) -> Envelope:
        envelope.user_id = self.uid
        self.db.add(envelope)
        self.db.flush()
        return envelope

    def save_envelope(self, envelope: Envelope) -> Envelope:
        self.db.add(envelope)
        self.db.flush()
        return envelope

    def delete_envelope(self, envelope: Envelope) -> None:
        self.db.delete(envelope)
        self.db.flush()

    # ---- fills and moves -------------------------------------------------------------------------

    def list(self) -> builtins.list[EnvelopeMove]:
        """Every fill and move, oldest first. One query, remembered for the request."""
        statement = (
            select(EnvelopeMove)
            .where(EnvelopeMove.user_id == self.uid)
            .order_by(EnvelopeMove.date, EnvelopeMove.created)  # pyrefly: ignore[bad-argument-type] (SQLModel column)
        )
        return list(remembered(self.db, ("envelope_moves", self.uid), lambda: self.db.exec(statement).all()))

    def add(self, move: EnvelopeMove) -> EnvelopeMove:
        move.user_id = self.uid
        self.db.add(move)
        self.db.flush()
        return move

    def add_many(self, moves: builtins.list[EnvelopeMove]) -> None:
        """Many moves in one flush (a restore)."""
        for move in moves:
            move.user_id = self.uid
            self.db.add(move)
        self.db.flush()

    def touching(self, envelope_id: UUID) -> builtins.list[EnvelopeMove]:
        return builtins.list(
            self.db.exec(
                select(EnvelopeMove).where(
                    EnvelopeMove.user_id == self.uid,
                    or_(EnvelopeMove.from_envelope_id == envelope_id, EnvelopeMove.to_envelope_id == envelope_id),
                )
            ).all()
        )

    # ---- spends ----------------------------------------------------------------------------------

    def spend_rows(self, date_to: date) -> builtins.list[tuple[UUID, UUID, Decimal, date]]:
        """Every part of an entry spent from an envelope, of entries dated up to a day, as (transaction, envelope,
        amount, date) rows. One query, remembered for the request."""
        statement = (
            select(EnvelopeSpend.transaction_id, EnvelopeSpend.envelope_id, EnvelopeSpend.amount, Transaction.date)
            .join(Transaction, Transaction.id == EnvelopeSpend.transaction_id)
            .where(EnvelopeSpend.user_id == self.uid, Transaction.user_id == self.uid, Transaction.date <= date_to)
        )
        rows = remembered(self.db, ("envelope_spends", self.uid, date_to), lambda: self.db.exec(statement).all())
        return [(t, e, a, d) for t, e, a, d in rows]

    def spends_of(self, transaction_ids: builtins.list[UUID]) -> dict[UUID, builtins.list[EnvelopeSpend]]:
        """The envelope parts of several entries, in one query."""
        found: dict[UUID, builtins.list[EnvelopeSpend]] = {}
        if not transaction_ids:
            return found
        rows = self.db.exec(
            select(EnvelopeSpend).where(
                EnvelopeSpend.user_id == self.uid, col(EnvelopeSpend.transaction_id).in_(transaction_ids)
            )
        ).all()
        for row in rows:
            found.setdefault(row.transaction_id, []).append(row)
        return found

    def all_spends(self) -> builtins.list[EnvelopeSpend]:
        return builtins.list(self.db.exec(select(EnvelopeSpend).where(EnvelopeSpend.user_id == self.uid)).all())

    def uses(self, envelope_id: UUID) -> bool:
        """Whether anything was ever put in, moved or spent from the envelope."""
        if self.touching(envelope_id):
            return True
        return (
            self.db.exec(
                select(EnvelopeSpend.id).where(
                    EnvelopeSpend.user_id == self.uid, EnvelopeSpend.envelope_id == envelope_id
                )
            ).first()
            is not None
        )

    def set_spends(self, transaction_id: UUID, parts: builtins.list[tuple[UUID, Decimal]]) -> None:
        """Make an entry's envelope parts the given (envelope, signed amount) pairs; nothing is committed."""
        for old in self.spends_of([transaction_id]).get(transaction_id, []):
            self.db.delete(old)
        self.db.flush()
        for envelope_id, amount in parts:
            self.db.add(
                EnvelopeSpend(user_id=self.uid, transaction_id=transaction_id, envelope_id=envelope_id, amount=amount)
            )
        self.db.flush()

    def add_spends(self, spends: builtins.list[EnvelopeSpend]) -> None:
        """Many parts in one flush (a restore)."""
        for spend in spends:
            spend.user_id = self.uid
            self.db.add(spend)
        self.db.flush()
