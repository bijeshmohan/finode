"""Classic envelopes (docs/developer/envelopes.md, docs/developer/categories-and-envelopes.md): an envelope is an
account outside the ledger, apart from categories (the owner's rule, 2026-12-19), with a balance that carries forward
for ever. Money gets in by dated fills and moves (`envelope_moves`) and leaves when an entry that takes money out of
the budget is split across envelopes (`envelope_spends`, services/envelope_split.py); Unallocated is what the budget's
accounts hold beyond what is in the envelopes. Nothing here posts to the books.

Spending that is not (all) split across envelopes yet is in none: it lowers Unallocated and waits to be filed.
"""

from dataclasses import dataclass, field
from datetime import date
from decimal import Decimal
from uuid import UUID

from ..clock import local_today
from ..config import settings
from ..limits import ensure_room
from ..models.envelope import Envelope, EnvelopeMove
from ..models.transaction import PostingSide
from ..repositories import TransactionRepository
from ..repositories.envelope import EnvelopeRepository
from ..schemas.envelope import (
    EnvelopeCreate,
    EnvelopeDetailRead,
    EnvelopeInfo,
    EnvelopeLast,
    EnvelopeLine,
    EnvelopeMoveCreate,
    EnvelopeMoveRead,
    EnvelopePart,
    EnvelopePartRead,
    EnvelopeRead,
    EnvelopeSplitRead,
    EnvelopesRead,
    EnvelopeUpdate,
)
from .account import AccountService
from .account_types import in_budget as budgeted
from .envelope_split import EnvelopeError, EnvelopeSplit
from .transaction import decimal_places

ZERO = Decimal("0.00")

__all__ = ["ZERO", "EnvelopeError", "EnvelopeService"]


@dataclass
class _Fill:
    """A fill or move as the envelopes count it."""

    date: date
    from_id: UUID | None
    to_id: UUID | None
    amount: Decimal
    move_id: UUID | None = None
    note: str | None = None


@dataclass
class _Spend:
    date: date
    envelope_id: UUID
    transaction_id: UUID
    amount: Decimal  # positive: spent; negative: given back


@dataclass
class _Books:
    as_of: date
    cash: Decimal
    fills: list[_Fill]
    spends: list[_Spend]
    started: date | None
    envelopes: dict[UUID, Envelope] = field(default_factory=dict)
    # Each entry's budget flow (below zero: money left the budget), and its date.
    flows: dict[UUID, tuple[Decimal, date]] = field(default_factory=dict)


class EnvelopeService:
    def __init__(self, accounts: AccountService, tr: TransactionRepository, er: EnvelopeRepository):
        self.accounts = accounts
        self.tr = tr
        self.er = er

    # ---- reading ---------------------------------------------------------------------------------

    def _envelopes(self) -> dict[UUID, Envelope]:
        return {e.id: e for e in self.er.envelopes()}

    def _fills(self, as_of: date) -> list[_Fill]:
        fills = [
            _Fill(m.date, m.from_envelope_id, m.to_envelope_id, m.amount, m.id, m.note)
            for m in self.er.list()
            if m.date <= as_of
        ]
        fills.sort(key=lambda f: f.date)
        return fills

    def _books(self, as_of: date | None) -> _Books:
        as_of = as_of or local_today()
        envelopes = self._envelopes()
        fills = self._fills(as_of)
        started = fills[0].date if fills else None

        in_budget = {a.id for a in self.accounts.ar.list() if budgeted(a)}
        cash = ZERO
        flows: dict[UUID, tuple[Decimal, date]] = {}
        for p in self.tr.posting_rows(as_of):
            if p.account_id in in_budget:
                signed = p.amount if p.side == PostingSide.DEBIT else -p.amount
                cash += signed
                flow, _ = flows.get(p.transaction_id, (ZERO, p.date))
                flows[p.transaction_id] = (flow + signed, p.date)
        spends = [
            _Spend(when, envelope_id, transaction_id, amount)
            for transaction_id, envelope_id, amount, when in self.er.spend_rows(as_of)
            if envelope_id in envelopes
        ]
        spends.sort(key=lambda s: s.date)
        return _Books(as_of, cash, fills, spends, started, envelopes, flows)

    @staticmethod
    def _waiting(b: _Books) -> dict[UUID, Decimal]:
        """What of each entry's money that left the budget is in no envelope yet, since budgeting started."""
        split: dict[UUID, Decimal] = {}
        for s in b.spends:
            split[s.transaction_id] = split.get(s.transaction_id, ZERO) + s.amount
        waiting: dict[UUID, Decimal] = {}
        if b.started is None:
            return waiting
        for transaction_id, (flow, when) in b.flows.items():
            left = -flow - split.get(transaction_id, ZERO)
            if flow < 0 and when >= b.started and left > 0:
                waiting[transaction_id] = left
        return waiting

    @staticmethod
    def _balances(b: _Books) -> dict[UUID, Decimal]:
        balance = dict.fromkeys(b.envelopes, ZERO)
        for f in b.fills:
            if f.to_id in balance:
                balance[f.to_id] += f.amount
            if f.from_id in balance:
                balance[f.from_id] -= f.amount
        for s in b.spends:
            balance[s.envelope_id] -= s.amount
        return balance

    def _read(self, envelope: Envelope, b: _Books, balance: Decimal) -> EnvelopeRead:
        fills = [f for f in b.fills if f.to_id == envelope.id and f.from_id is None]
        last_fill = fills[-1] if fills else None
        spends = [s for s in b.spends if s.envelope_id == envelope.id and s.amount > 0]
        last_spend = spends[-1] if spends else None
        last: EnvelopeLast | None = None
        if last_spend is not None and (last_fill is None or last_spend.date >= last_fill.date):
            last = EnvelopeLast(kind="spend", amount=last_spend.amount, date=last_spend.date)
        elif last_fill is not None:
            last = EnvelopeLast(kind="fill", amount=last_fill.amount, date=last_fill.date)
        return EnvelopeRead(
            envelope_id=envelope.id,
            name=envelope.name,
            icon=envelope.icon,
            tint=envelope.tint,
            balance=balance,
            short=balance < 0,
            last_fill=last_fill.amount if last_fill else None,
            last=last,
            closed=envelope.closed_on is not None,
        )

    def view(self, as_of: date | None = None) -> EnvelopesRead:
        """Every envelope with what is in it, and Unallocated. Short envelopes first (most short first), then the rest
        by balance, biggest first; a closed envelope only while something is in it."""
        b = self._books(as_of)
        balances = self._balances(b)
        rows = [
            self._read(e, b, balances[e.id]) for e in b.envelopes.values() if e.closed_on is None or balances[e.id] != 0
        ]
        rows.sort(key=lambda r: (not r.short, -r.balance if not r.short else r.balance, r.name.casefold()))
        in_envelopes = sum(balances.values(), ZERO)
        return EnvelopesRead(
            as_of=b.as_of,
            currency=self.accounts.currency().code,
            cash=b.cash,
            in_envelopes=in_envelopes,
            unallocated=b.cash - in_envelopes,
            short_total=-sum((v for v in balances.values() if v < 0), ZERO),
            started=b.started,
            envelopes=rows,
            to_file=len(waiting := self._waiting(b)),
            to_file_total=sum(waiting.values(), ZERO),
            to_file_ids=list(waiting),
        )

    def _envelope(self, envelope_id: UUID) -> Envelope:
        found = self.er.envelope(envelope_id)
        if found is None:
            raise EnvelopeError("envelope not found!")
        return found

    def detail(self, envelope_id: UUID, as_of: date | None = None) -> EnvelopeDetailRead:
        """One envelope and its register, newest first, with what was in it after each line."""
        envelope = self._envelope(envelope_id)
        b = self._books(as_of)
        names = {e.id: e.name for e in b.envelopes.values()}
        mine = [s for s in b.spends if s.envelope_id == envelope.id]
        entries = self.tr.read_many(list({s.transaction_id for s in mine}))
        # One line per entry: an entry with several lines in this envelope shows their total.
        per_entry: dict[UUID, _Spend] = {}
        for s in mine:
            if s.transaction_id in per_entry:
                per_entry[s.transaction_id].amount += s.amount
            else:
                per_entry[s.transaction_id] = _Spend(s.date, s.envelope_id, s.transaction_id, s.amount)

        events: list[tuple[date, int, EnvelopeLine]] = []
        for n, f in enumerate(b.fills):
            if envelope.id not in (f.from_id, f.to_id):
                continue
            incoming = f.to_id == envelope.id
            other = f.from_id if incoming else f.to_id
            kind = ("fill" if incoming else "take_back") if other is None else ("move_in" if incoming else "move_out")
            line = EnvelopeLine(
                date=f.date,
                kind=kind,
                amount=f.amount if incoming else -f.amount,
                balance=ZERO,
                move_id=f.move_id,
                other_envelope_id=other,
                other_name=names.get(other) if other else None,
                note=f.note,
            )
            events.append((f.date, n, line))
        for n, s in enumerate(per_entry.values()):
            entry = entries.get(s.transaction_id)
            line = EnvelopeLine(
                date=s.date,
                kind="spend" if s.amount >= 0 else "refund",
                amount=-s.amount,
                balance=ZERO,
                transaction_id=s.transaction_id,
                payee=(entry.payee if entry else None),
                note=entry.comment if entry is not None and not entry.payee else None,
            )
            events.append((s.date, len(b.fills) + n, line))
        events.sort(key=lambda e: (e[0], e[1]))
        running = ZERO
        for _, _, line in events:
            running += line.amount
            line.balance = running
        balance = self._balances(b)[envelope.id]
        return EnvelopeDetailRead(
            envelope=self._read(envelope, b, balance),
            currency=self.accounts.currency().code,
            lines=[line for _, _, line in reversed(events)],
        )

    def has_budget_accounts(self) -> bool:
        return any(budgeted(a) for a in self.accounts.ar.list())

    def started(self) -> bool:
        return bool(self.er.list())

    # ---- fills and moves -------------------------------------------------------------------------

    def _check_amount(self, amount: Decimal) -> None:
        currency = self.accounts.currency()
        if amount <= 0:
            raise EnvelopeError("the amount must be positive!")
        if decimal_places(amount) > currency.decimals:
            raise EnvelopeError(f"{currency.code} amounts can have at most {currency.decimals} decimal places!")

    def _check_room(self, envelope_id: UUID | None, amount: Decimal, when: date, allow_short: bool) -> None:
        """Taking more out of an envelope than it holds on the day makes it short: only when asked to."""
        if envelope_id is None or allow_short:
            return
        held = self._balances(self._books(max(when, local_today())))[envelope_id]
        if amount > held:
            name = self._envelope(envelope_id).name
            raise EnvelopeError(
                f"'{name}' holds only {max(held, ZERO):f}: taking {amount:f} would leave it short "
                "(say so to do it anyway)!"
            )

    def _move_read(self, move: EnvelopeMove) -> EnvelopeMoveRead:
        return EnvelopeMoveRead(
            id=move.id,
            date=move.date,
            from_envelope_id=move.from_envelope_id,
            to_envelope_id=move.to_envelope_id,
            amount=move.amount,
            note=move.note,
        )

    def move(self, data: EnvelopeMoveCreate) -> EnvelopeMoveRead:
        """Fill an envelope (from Unallocated), move money between two, or take it back to Unallocated."""
        if data.from_envelope_id is None and data.to_envelope_id is None:
            raise EnvelopeError("choose an envelope to move money into or out of!")
        if data.from_envelope_id == data.to_envelope_id:
            raise EnvelopeError("choose two different envelopes!")
        for envelope_id in (data.from_envelope_id, data.to_envelope_id):
            if envelope_id is not None:
                envelope = self._envelope(envelope_id)
                if envelope.closed_on is not None and envelope_id == data.to_envelope_id:
                    raise EnvelopeError(f"'{envelope.name}' is closed: reopen it to put money in!")
        self._check_amount(data.amount)
        when = data.date or local_today()
        self._check_room(data.from_envelope_id, data.amount, when, data.allow_short)
        move = self.er.add(
            EnvelopeMove(
                user_id=self.er.uid,
                date=when,
                from_envelope_id=data.from_envelope_id,
                to_envelope_id=data.to_envelope_id,
                amount=data.amount,
                note=data.note,
            )
        )
        self.er.db.commit()
        return self._move_read(move)

    def fill_many(self, fills: dict[UUID, Decimal], when: date | None = None) -> list[EnvelopeMoveRead]:
        """Fill several envelopes from Unallocated in one save (zero amounts are skipped)."""
        when = when or local_today()
        wanted = {k: v for k, v in fills.items() if v != 0}
        if not wanted:
            raise EnvelopeError("type an amount for at least one envelope!")
        for envelope_id, amount in wanted.items():
            envelope = self._envelope(envelope_id)
            if envelope.closed_on is not None:
                raise EnvelopeError(f"'{envelope.name}' is closed: reopen it to put money in!")
            self._check_amount(amount)
        made = [
            self.er.add(EnvelopeMove(user_id=self.er.uid, date=when, to_envelope_id=envelope_id, amount=amount))
            for envelope_id, amount in wanted.items()
        ]
        self.er.db.commit()
        return [self._move_read(m) for m in made]

    # ---- the envelopes themselves ----------------------------------------------------------------

    @staticmethod
    def info(envelope: Envelope) -> EnvelopeInfo:
        return EnvelopeInfo(
            id=envelope.id,
            name=envelope.name,
            icon=envelope.icon,
            tint=envelope.tint,
            details=envelope.details,
            closed=envelope.closed_on is not None,
        )

    def get(self, envelope_id: UUID) -> EnvelopeInfo:
        return self.info(self._envelope(envelope_id))

    def _check_name_free(self, name: str, exclude: UUID | None = None) -> None:
        wanted = name.casefold()
        for other in self.er.envelopes():
            if other.id != exclude and other.name.casefold() == wanted:
                raise EnvelopeError(f"you already have an envelope called '{other.name}'!")

    def create(self, data: EnvelopeCreate) -> EnvelopeInfo:
        try:
            ensure_room(len(self.er.envelopes()), settings.max_categories, "envelopes")
        except ValueError as e:
            raise EnvelopeError(str(e)) from None
        self._check_name_free(data.name)
        made = self.er.add_envelope(
            Envelope(user_id=self.er.uid, name=data.name, icon=data.icon, tint=data.tint, details=data.details)
        )
        self.er.db.commit()
        return self.info(made)

    def update(self, envelope_id: UUID, data: EnvelopeUpdate) -> EnvelopeInfo:
        """Rename it, change its note, its icon or its colour."""
        envelope = self._envelope(envelope_id)
        if data.name is not None and data.name != envelope.name:
            self._check_name_free(data.name, exclude=envelope_id)
            envelope.name = data.name
        if data.icon is not None:
            envelope.icon = data.icon
        if "tint" in data.model_fields_set:
            envelope.tint = data.tint
        if "details" in data.model_fields_set:
            envelope.details = data.details
        self.er.save_envelope(envelope)
        self.er.db.commit()
        return self.info(envelope)

    def close(self, envelope_id: UUID) -> EnvelopeInfo:
        """No longer offered, history kept. What is left in it goes back to Unallocated (a take-back dated today); a
        short envelope stays short until covered."""
        envelope = self._envelope(envelope_id)
        if envelope.closed_on is None:
            today = local_today()
            held = self._balances(self._books(today))[envelope_id]
            if held > 0:
                self.er.add(
                    EnvelopeMove(
                        user_id=self.er.uid, date=today, from_envelope_id=envelope_id, amount=held, note="Closed"
                    )
                )
            envelope.closed_on = today
            self.er.save_envelope(envelope)
        self.er.db.commit()
        return self.info(envelope)

    def reopen(self, envelope_id: UUID) -> EnvelopeInfo:
        envelope = self._envelope(envelope_id)
        envelope.closed_on = None
        self.er.save_envelope(envelope)
        self.er.db.commit()
        return self.info(envelope)

    def delete(self, envelope_id: UUID) -> tuple[str, EnvelopeInfo]:
        """Remove an envelope nothing ever went into or out of; one with history is closed instead. Returns
        ("deleted" or "closed", the envelope)."""
        envelope = self._envelope(envelope_id)
        if self.er.uses(envelope_id):
            return "closed", self.close(envelope_id)
        before = self.info(envelope)
        self.er.delete_envelope(envelope)
        self.er.db.commit()
        return "deleted", before

    # ---- an entry's split ------------------------------------------------------------------------

    def _splitter(self) -> EnvelopeSplit:
        return EnvelopeSplit(self.er, self.accounts.ar, self.accounts.currency().decimals)

    def split(self, transaction_id: UUID) -> EnvelopeSplitRead:
        """How an entry's money that crossed the budget's edge is split across envelopes."""
        if self.tr.read(transaction_id) is None:
            raise EnvelopeError("transaction not found!")
        postings = self.tr.postings(transaction_id)
        flow = self._splitter().flow(postings)
        envelopes = self._envelopes()
        parts = [
            EnvelopePartRead(
                envelope_id=s.envelope_id,
                name=envelopes[s.envelope_id].name,
                icon=envelopes[s.envelope_id].icon,
                tint=envelopes[s.envelope_id].tint,
                amount=abs(s.amount),
            )
            for s in self.er.spends_of([transaction_id]).get(transaction_id, [])
            if s.envelope_id in envelopes
        ]
        parts.sort(key=lambda p: (-p.amount, p.name.casefold()))
        held = sum((p.amount for p in parts), ZERO)
        return EnvelopeSplitRead(
            transaction_id=transaction_id,
            direction="out" if flow < 0 else "in" if flow > 0 else "none",
            flow=abs(flow),
            split=held,
            left=abs(flow) - held,
            parts=parts,
        )

    def set_split(self, transaction_id: UUID, parts: list[EnvelopePart]) -> EnvelopeSplitRead:
        """Make an entry's envelope split the given parts ([] takes it off), and save."""
        if self.tr.read(transaction_id) is None:
            raise EnvelopeError("transaction not found!")
        self._splitter().save(transaction_id, self.tr.postings(transaction_id), parts)
        self.er.db.commit()
        return self.split(transaction_id)

    def waiting(self, as_of: date | None = None) -> dict[UUID, Decimal]:
        """Entries since budgeting started whose money left the budget and is not all in envelopes: what is left of
        each, by entry."""
        return self._waiting(self._books(as_of))
