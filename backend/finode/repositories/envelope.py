"""Persistence for the budget ledger: envelopes, moves and their legs; always filtered by the user's id. What is
remembered for the request is forgotten on every flush (repositories/cache.py).

A move that an entry causes is written from here by TransactionRepository, in the same flushes as the entry's lines, so
the two ledgers are saved, changed and deleted together. Nothing else may write one."""

import builtins
from collections.abc import Iterable, Mapping, Sequence
from dataclasses import dataclass
from datetime import date
from decimal import Decimal
from typing import NamedTuple
from uuid import UUID

from sqlalchemy import delete, update
from sqlalchemy.orm import aliased
from sqlmodel import Session, col, select

from ..clock import LAST_DAY
from ..models.account import BUDGET_KEYS, CREDIT_KEY, OPENING_BALANCES_ACCOUNT_NAME
from ..models.envelope import CREDIT, INFLOW, OUTFLOW, UNALLOCATED, Envelope, Leg, Move
from ..models.transaction import Posting, PostingSide
from .account import AccountRepository
from .book import BookRepository
from .cache import remembered
from .merges import MergeRepository

ZERO = Decimal(0)
# An entry's envelope split: what was spent from each envelope (below zero: given back to it).
Parts = Sequence[tuple[UUID, Decimal]]


class LegRow(NamedTuple):
    """A leg with its move: what every balance and register is worked out from."""

    move_id: UUID
    transaction_id: UUID | None
    date: date
    note: str | None
    envelope_id: UUID
    amount: Decimal


@dataclass(frozen=True)
class Fill:
    """A move the person made. An empty side is Unallocated: from empty is a fill, to empty a take-back."""

    id: UUID
    date: date
    from_id: UUID | None
    to_id: UUID | None
    amount: Decimal
    note: str | None = None


@dataclass(frozen=True)
class NewFill:
    date: date
    from_id: UUID | None
    to_id: UUID | None
    amount: Decimal
    note: str | None = None
    # The id a phone gave it while it was offline.
    id: UUID | None = None


class EntryMove(NamedTuple):
    """What the budget ledger needs to know of an entry: its day, what it moved across the budget's edge (below zero:
    out), how much more is owed on Credit accounts after it (below zero: less, a repayment) and its envelope split."""

    transaction_id: UUID
    date: date
    flow: Decimal
    owed: Decimal
    parts: Parts


class Ledger(NamedTuple):
    book_id: UUID
    # finode's own envelopes, by key.
    system: dict[str, UUID]


class EnvelopeRepository:
    def __init__(self, db: Session, uid: UUID):
        self.db = db
        self.uid = uid

    # ---- envelopes -------------------------------------------------------------------------------

    def _every(self) -> builtins.list[Envelope]:
        """Every envelope, finode's own too, A to Z. One query, remembered for the request."""
        statement = select(Envelope).where(Envelope.user_id == self.uid).order_by(Envelope.name)
        return remembered(self.db, ("envelopes", self.uid), lambda: self.db.exec(statement).all())

    def envelopes(self) -> builtins.list[Envelope]:
        """The person's envelopes, closed ones too, A to Z (finode's own are left out)."""
        return [e for e in self._every() if e.system_key is None]

    def envelope(self, envelope_id: UUID) -> Envelope | None:
        return next((e for e in self.envelopes() if e.id == envelope_id), None)

    def system(self) -> dict[str, UUID]:
        """The ids of finode's own envelopes by their key. They are made with the book."""
        return {e.system_key: e.id for e in self._every() if e.system_key is not None}

    def ledger(self) -> Ledger:
        """What writing a move needs: the book it goes in (a new person's, and its envelopes, are made on first use) and
        finode's own envelopes. Two reads at most, none when both are remembered."""
        book_id = self.book_id()
        return Ledger(book_id, self.system())

    def add_envelope(self, envelope: Envelope) -> Envelope:
        envelope.user_id = self.uid
        self.db.add(envelope)
        self.db.flush()
        return envelope

    def book_id(self) -> UUID:
        """The book new envelopes and moves go in."""
        return BookRepository(self.db, self.uid).current_id()

    def save_envelope(self, envelope: Envelope) -> Envelope:
        self.db.add(envelope)
        self.db.flush()
        return envelope

    def delete_envelope(self, envelope: Envelope) -> None:
        self.db.delete(envelope)
        self.db.flush()

    def uses(self, envelope_id: UUID) -> bool:
        """Whether anything was ever put in, moved or spent from the envelope."""
        statement = select(Leg.id).where(Leg.user_id == self.uid, Leg.envelope_id == envelope_id)
        return self.db.exec(statement).first() is not None

    def merge(self, source: UUID, target: UUID) -> None:
        """Every leg of one envelope becomes the other's. A move may have one leg for each envelope, so where it has both
        they are added up: an entry split across the two spent the sum from the one that stays, and a move of the
        person's between the two says nothing any more and goes. Where it went is remembered. Nothing is committed."""
        MergeRepository(self.db, self.uid).record(source, target)
        ours, theirs = aliased(Leg), aliased(Leg)
        both = self.db.exec(
            select(ours.move_id, ours.id, theirs.id, ours.amount + theirs.amount)
            .join(theirs, theirs.move_id == ours.move_id)
            .where(
                ours.user_id == self.uid,
                theirs.user_id == self.uid,
                ours.envelope_id == source,
                theirs.envelope_id == target,
            )
        ).all()
        gone = [leg_id for _, leg_id, _, _ in both]
        for _, _, kept_id, total in both:
            if total == 0:
                gone.append(kept_id)
            else:
                self.db.exec(update(Leg).where(Leg.user_id == self.uid, Leg.id == kept_id).values(amount=total))
        if gone:
            self.db.exec(delete(Leg).where(Leg.user_id == self.uid, col(Leg.id).in_(gone)))
        self.db.exec(update(Leg).where(Leg.user_id == self.uid, Leg.envelope_id == source).values(envelope_id=target))
        emptied = [move_id for move_id, _, _, total in both if total == 0]
        if emptied:
            left = select(Leg.id).where(Leg.user_id == self.uid, Leg.move_id == Move.id).exists()
            self.db.exec(delete(Move).where(Move.user_id == self.uid, col(Move.id).in_(emptied), ~left))
        self.db.expire_all()  # the bulk statements above changed rows the session may hold

    # ---- reading the ledger ----------------------------------------------------------------------

    def legs(self, date_to: date = LAST_DAY) -> builtins.list[LegRow]:
        """Every leg of the moves dated up to a day, oldest move first. One query for them all, remembered for the
        request."""
        statement = (
            select(Move.id, Move.transaction_id, Move.date, Move.note, Leg.envelope_id, Leg.amount)
            .join(Leg, Leg.move_id == Move.id)
            .where(Move.user_id == self.uid, Leg.user_id == self.uid)
            .order_by(col(Move.date), col(Move.created), col(Move.id))
        )
        rows = remembered(self.db, ("legs", self.uid), lambda: [LegRow(*row) for row in self.db.exec(statement).all()])
        return [row for row in rows if row.date <= date_to]

    def fills(self, date_to: date = LAST_DAY) -> builtins.list[Fill]:
        """The moves the person made up to a day (not those an entry caused), oldest first."""
        unallocated = self.system().get(UNALLOCATED)
        sides: dict[UUID, dict[bool, LegRow]] = {}
        for leg in self.legs(date_to):
            if leg.transaction_id is None:
                sides.setdefault(leg.move_id, {})[leg.amount > 0] = leg

        def own(leg: LegRow) -> UUID | None:
            return None if leg.envelope_id == unallocated else leg.envelope_id

        return [
            Fill(move_id, legs[True].date, own(legs[False]), own(legs[True]), legs[True].amount, legs[True].note)
            for move_id, legs in sides.items()
        ]

    def spend_rows(self, date_to: date = LAST_DAY) -> builtins.list[tuple[UUID, UUID, Decimal, date]]:
        """What entries dated up to a day spent from the person's envelopes, as (transaction, envelope, amount, date)
        rows: above zero spent, below zero given back."""
        system = set(self.system().values())
        return [
            (leg.transaction_id, leg.envelope_id, -leg.amount, leg.date)
            for leg in self.legs(date_to)
            if leg.transaction_id is not None and leg.envelope_id not in system
        ]

    def credit_rows(self, date_to: date = LAST_DAY) -> builtins.list[LegRow]:
        """Every leg of Credit Dues dated up to a day, oldest first: an entry's (above zero kept for a new debt, below
        zero went to pay one) and the person's moves in and out (2026-12-23)."""
        credit = self.system().get(CREDIT)
        return [leg for leg in self.legs(date_to) if leg.envelope_id == credit]

    def credit_owed(self, date_to: date = LAST_DAY) -> Decimal:
        """What is owed on Credit accounts on a day, as the entries put it in Credit Dues (the person's moves aside)."""
        return sum((leg.amount for leg in self.credit_rows(date_to) if leg.transaction_id is not None), Decimal("0.00"))

    def dues_paid(self, transaction_id: UUID) -> Decimal:
        """What an entry took out of Credit Dues, whatever its day (zero when it put money in or left it alone)."""
        moved = sum((leg.amount for leg in self.credit_rows() if leg.transaction_id == transaction_id), Decimal("0.00"))
        return max(-moved, Decimal("0.00"))

    def unfiled(self, date_to: date = LAST_DAY) -> dict[UUID, tuple[Decimal, date]]:
        """The entries whose money left the budget and is not all in envelopes: what came out of Unallocated for each,
        and its day. The part against Opening Balances is left out: what an account already owed, or a balance put
        right, is not spending, so Unallocated takes it and it waits for no envelope (2026-12-23)."""
        system = self.system()
        edge = {system.get(key) for key in (INFLOW, OUTFLOW, CREDIT)}  # together, what crossed the budget's edge
        left_budget: dict[UUID, Decimal] = {}
        taken: dict[UUID, tuple[Decimal, date]] = {}
        for leg in self.legs(date_to):
            if leg.transaction_id is None:
                continue
            if leg.envelope_id in edge:
                left_budget[leg.transaction_id] = left_budget.get(leg.transaction_id, ZERO) + leg.amount
            elif leg.envelope_id == system.get(UNALLOCATED) and leg.amount < 0:
                taken[leg.transaction_id] = (-leg.amount, leg.date)
        taken = {t: found for t, found in taken.items() if left_budget.get(t, ZERO) > 0}
        if not taken:
            return taken
        opening = self._against_opening_balances()
        return {
            t: (left - opening.get(t, ZERO), when) for t, (left, when) in taken.items() if left > opening.get(t, ZERO)
        }

    def _against_opening_balances(self) -> dict[UUID, Decimal]:
        """What each entry took off balances through Opening Balances (its debits there less its credits), for the
        entries that took any. One query, remembered for the request."""
        accounts = AccountRepository(self.db, self.uid)
        equity_id = accounts.root_ids().get("Equity")
        opening_id = next(
            (
                a.id
                for a in accounts.list()
                if a.name == OPENING_BALANCES_ACCOUNT_NAME and a.parent_id is not None and a.parent_id == equity_id
            ),
            None,
        )
        if opening_id is None:
            return {}
        statement = select(Posting.transaction_id, Posting.side, Posting.amount).where(
            Posting.user_id == self.uid, Posting.account_id == opening_id
        )
        taken: dict[UUID, Decimal] = {}
        for transaction_id, side, amount in remembered(
            self.db, ("opening_lines", self.uid), lambda: self.db.exec(statement).all()
        ):
            taken[transaction_id] = taken.get(transaction_id, ZERO) + (amount if side == PostingSide.DEBIT else -amount)
        return {t: amount for t, amount in taken.items() if amount > 0}

    def balances(self, date_to: date = LAST_DAY) -> dict[UUID, Decimal]:
        """What is in every envelope on a day, finode's own too (Inflow is below zero: all that ever came in)."""
        held = {e.id: Decimal("0.00") for e in self._every()}
        for leg in self.legs(date_to):
            held[leg.envelope_id] += leg.amount
        return held

    def spends_of(self, transaction_ids: builtins.list[UUID]) -> dict[UUID, builtins.list[tuple[UUID, Decimal]]]:
        """The envelope splits of some entries, in one query (and the envelopes')."""
        found: dict[UUID, builtins.list[tuple[UUID, Decimal]]] = {}
        if not transaction_ids:
            return found
        system = set(self.system().values())
        rows = self.db.exec(
            select(Move.transaction_id, Leg.envelope_id, Leg.amount)
            .join(Leg, Leg.move_id == Move.id)
            .where(Move.user_id == self.uid, Leg.user_id == self.uid, col(Move.transaction_id).in_(transaction_ids))
        ).all()
        for transaction_id, envelope_id, amount in rows:
            if transaction_id is not None and envelope_id not in system:
                found.setdefault(transaction_id, []).append((envelope_id, -amount))
        return found

    # ---- the person's moves ----------------------------------------------------------------------

    def add_fills(self, fills: Iterable[NewFill]) -> builtins.list[Fill]:
        """Write some moves of the person's, together."""
        book_id, system = self.ledger()
        fills = builtins.list(fills)
        made = [
            Move(
                **({"id": f.id} if f.id else {}),
                user_id=self.uid,
                book_id=book_id,
                date=f.date,
                transaction_id=None,
                note=f.note,
            )
            for f in fills
        ]
        self.db.add_all(made)
        self.db.flush()
        for move, f in zip(made, fills, strict=True):
            self._add_legs(
                move,
                {
                    f.from_id or system[UNALLOCATED]: -f.amount,
                    f.to_id or system[UNALLOCATED]: f.amount,
                },
            )
        self.db.flush()
        return [Fill(m.id, f.date, f.from_id, f.to_id, f.amount, f.note) for m, f in zip(made, fills, strict=True)]

    def _add_legs(self, move: Move, amounts: Mapping[UUID, Decimal]) -> None:
        """The one place a leg is made: a move's legs always add up to zero."""
        if sum(amounts.values(), ZERO) != 0:
            raise ValueError("a move's legs must add up to zero!")
        for envelope_id, amount in amounts.items():
            self.db.add(
                Leg(user_id=self.uid, book_id=move.book_id, move_id=move.id, envelope_id=envelope_id, amount=amount)
            )

    # ---- the moves entries cause -----------------------------------------------------------------

    def budget_accounts(self) -> set[UUID]:
        """The accounts whose money is budgeted."""
        return {a.id for a in AccountRepository(self.db, self.uid).list() if a.type in BUDGET_KEYS}

    def credit_accounts(self) -> set[UUID]:
        """Of those, the ones that hold what is owed (Credit, a person's included)."""
        return {a.id for a in AccountRepository(self.db, self.uid).list() if a.type == CREDIT_KEY}

    @staticmethod
    def _entry_legs(system: dict[str, UUID], entry: EntryMove) -> dict[UUID, Decimal]:
        """The legs of an entry. What it added to what is owed on Credit accounts goes to Credit Dues, and a
        repayment comes out of it; what left the Cash accounts goes to Outflow and what reached them comes from Inflow.
        The split says which envelopes paid or got money back, and the rest is Unallocated's."""
        legs: dict[UUID, Decimal] = {}
        cash = entry.flow + entry.owed  # the budget's money is what is in Cash less what is owed on Credit
        if cash != 0:
            legs[system[OUTFLOW] if cash < 0 else system[INFLOW]] = -cash
        legs[system[CREDIT]] = entry.owed
        for envelope_id, amount in entry.parts:
            legs[envelope_id] = legs.get(envelope_id, ZERO) - amount
        legs[system[UNALLOCATED]] = -sum(legs.values(), ZERO)
        return {envelope_id: amount for envelope_id, amount in legs.items() if amount != 0}

    def post_entries(self, entries: Iterable[EntryMove], ledger: Ledger | None = None) -> None:
        """Write the moves of new entries, together. One that moves nothing in the budget and changes nothing owed on Credit has none. A caller that has
        just written the entries hands over the `ledger` it read before that."""
        entries = [e for e in entries if e.flow != 0 or e.owed != 0 or e.parts]
        if not entries:
            return
        book_id, system = ledger or self.ledger()
        wanted = [(e, legs) for e in entries if (legs := self._entry_legs(system, e))]
        if not wanted:
            return
        made = [
            Move(user_id=self.uid, book_id=book_id, date=e.date, transaction_id=e.transaction_id) for e, _ in wanted
        ]
        self.db.add_all(made)
        self.db.flush()
        for move, (_, legs) in zip(made, wanted, strict=True):
            self._add_legs(move, legs)
        self.db.flush()

    def unpost_entries(self, transaction_ids: builtins.list[UUID]) -> None:
        """Take away the moves some entries caused: the money goes back to where it was."""
        if not transaction_ids:
            return
        moves = self.db.exec(
            select(Move).where(Move.user_id == self.uid, col(Move.transaction_id).in_(transaction_ids))
        ).all()
        if not moves:
            return
        legs = select(Leg).where(Leg.user_id == self.uid, col(Leg.move_id).in_([m.id for m in moves]))
        for leg in self.db.exec(legs).all():
            self.db.delete(leg)
        self.db.flush()
        for move in moves:
            self.db.delete(move)
        self.db.flush()

    def repost_entries(self, entries: builtins.list[EntryMove]) -> None:
        """Make the moves of some entries what they should be now."""
        self.unpost_entries([e.transaction_id for e in entries])
        self.post_entries(entries)

    def out_of_step(self, entries: Iterable[EntryMove]) -> builtins.list[EntryMove]:
        """Of all the person's entries as the books have them, those whose move says something else (or is missing).
        Always none, unless a new way of writing entries went around TransactionRepository."""
        stored: dict[UUID, tuple[date, dict[UUID, Decimal]]] = {}
        for leg in self.legs():
            if leg.transaction_id is not None:
                stored.setdefault(leg.transaction_id, (leg.date, {}))[1][leg.envelope_id] = leg.amount
        wrong = []
        system = self.system()
        for e in entries:
            legs = self._entry_legs(system, e)
            if stored.get(e.transaction_id) != ((e.date, legs) if legs else None):
                wrong.append(e)
        return wrong
