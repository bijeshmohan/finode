"""Envelopes: balances, registers, fills and moves (docs/developer/reference/budget.md). The budget is a ledger of its
own (`envelopes`, `moves`, `legs`; repositories/envelope.py), apart from the books and from categories (the owner's
rule, 2026-12-19). An envelope's balance is the sum of its legs and carries forward for ever. Money gets in by the
person's dated fills and moves and leaves when an entry that takes money out of the budget is split across envelopes
(services/ledger/envelope_split.py). Unallocated is finode's own envelope: what came in and is in no other yet. So is Credit
Dues (the owner's rule, 2026-12-23): what is spent on a Credit account goes from its envelope (or Unallocated)
into it, and paying the bill takes it out, so it holds what is owed. The person may move money out of it (living on
credit for a while): it is then short by what it holds less than is owed, like any other envelope, until covered.
Nothing here posts to the books.

Spending that is not (all) split across envelopes yet came out of Unallocated, and waits to be filed.
"""

from dataclasses import dataclass
from datetime import date
from decimal import Decimal
from uuid import UUID, uuid4

from ...clock import local_today
from ...config import settings
from ...limits import ensure_room
from ...models.account import CREDIT_KEY
from ...models.envelope import CREDIT, SYSTEM_ENVELOPES, UNALLOCATED, Envelope
from ...repositories import TransactionRepository
from ...repositories.envelope import EnvelopeRepository, Fill, NewFill
from ...schemas.envelope import (
    EnvelopeCreate,
    EnvelopeDetailRead,
    EnvelopeInfo,
    EnvelopeLast,
    EnvelopeLine,
    EnvelopeMergeResult,
    EnvelopeMoveCreate,
    EnvelopeMoveRead,
    EnvelopePart,
    EnvelopePartRead,
    EnvelopeRead,
    EnvelopeSplitRead,
    EnvelopesRead,
    EnvelopeUpdate,
)
from ...schemas.transaction import TransactionRead
from ..ledger.account import AccountService
from ..ledger.account_types import in_budget as budgeted
from ..ledger.envelope_split import EnvelopeError, EnvelopeSplit
from ..ledger.transaction import decimal_places

ZERO = Decimal("0.00")
# What finode's own envelopes are called, by key.
OWN_NAMES = {key: name for key, name, _ in SYSTEM_ENVELOPES}

__all__ = ["ZERO", "EnvelopeError", "EnvelopeService"]


@dataclass
class _Spend:
    date: date
    envelope_id: UUID
    transaction_id: UUID
    amount: Decimal  # positive: spent; negative: given back


@dataclass
class _Budget:
    """The budget ledger up to a day."""

    as_of: date
    fills: list[Fill]
    spends: list[_Spend]
    started: date | None
    envelopes: dict[UUID, Envelope]
    # What is in each envelope, finode's own (`system`, by key) too.
    balances: dict[UUID, Decimal]
    system: dict[str, UUID]
    # What of each entry's money that left the budget is in no envelope yet, since budgeting started.
    waiting: dict[UUID, Decimal]

    def in_system(self, key: str) -> Decimal:
        return self.balances.get(self.system.get(key, UUID(int=0)), ZERO)


class EnvelopeService:
    def __init__(self, accounts: AccountService, tr: TransactionRepository, er: EnvelopeRepository):
        self.accounts = accounts
        self.tr = tr
        self.er = er

    # ---- reading ---------------------------------------------------------------------------------

    def _envelopes(self) -> dict[UUID, Envelope]:
        return {e.id: e for e in self.er.envelopes()}

    def _budget(self, as_of: date | None) -> _Budget:
        as_of = as_of or local_today()
        fills = self.er.fills(as_of)
        started = fills[0].date if fills else None
        spends = [_Spend(when, e, t, amount) for t, e, amount, when in self.er.spend_rows(as_of)]
        unfiled = self.er.unfiled(as_of) if started is not None else {}
        return _Budget(
            as_of=as_of,
            fills=fills,
            spends=spends,
            started=started,
            envelopes=self._envelopes(),
            balances=self.er.balances(as_of),
            system=self.er.system(),
            waiting={t: left for t, (left, when) in unfiled.items() if started is not None and when >= started},
        )

    def _held(self, envelope_id: UUID, as_of: date) -> Decimal:
        return self.er.balances(as_of)[envelope_id]

    def _read(self, envelope: Envelope, b: _Budget, balance: Decimal) -> EnvelopeRead:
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
            balance=balance,
            short=balance < 0,
            to_cover=max(-balance, ZERO),
            last_fill=last_fill.amount if last_fill else None,
            last=last,
            closed=envelope.closed_on is not None,
        )

    def view(self, as_of: date | None = None) -> EnvelopesRead:
        """Every envelope with what is in it, and Unallocated. Short envelopes first (most short first), then the rest
        by balance, biggest first; a closed envelope only while something is in it."""
        b = self._budget(as_of)
        balances = {envelope_id: b.balances[envelope_id] for envelope_id in b.envelopes}
        rows = [
            self._read(e, b, balances[e.id]) for e in b.envelopes.values() if e.closed_on is None or balances[e.id] != 0
        ]
        rows.sort(key=lambda r: (not r.short, -r.balance if not r.short else r.balance, r.name.casefold()))
        credit = self._credit(b)
        # Credit Dues counts for what it holds above what is owed (below zero: short), as a short envelope does.
        spare = credit.balance - (credit.owed or ZERO) if credit else ZERO
        in_envelopes = sum(balances.values(), ZERO) + spare
        unallocated = b.in_system(UNALLOCATED)
        return EnvelopesRead(
            as_of=b.as_of,
            currency=self.accounts.currency().code,
            cash=unallocated + in_envelopes,
            in_envelopes=in_envelopes,
            unallocated=unallocated,
            short_total=-sum((v for v in balances.values() if v < 0), ZERO) + (credit.to_cover if credit else ZERO),
            credit=credit,
            started=b.started,
            envelopes=rows,
            to_file=len(b.waiting),
            to_file_total=sum(b.waiting.values(), ZERO),
            to_file_ids=list(b.waiting),
        )

    def _credit(self, b: _Budget) -> EnvelopeRead | None:
        """Credit Dues, for someone who has a Credit account of their own, owes something or has money in it."""
        balance, owed = b.in_system(CREDIT), self.er.credit_owed(b.as_of)
        if (
            balance == 0
            and owed == 0
            and not any(a.type == CREDIT_KEY and a.contact_id is None for a in self.accounts.ar.list())
        ):
            return None
        return self._credit_read(b.system[CREDIT], balance, owed)

    @staticmethod
    def _credit_read(envelope_id: UUID, balance: Decimal, owed: Decimal) -> EnvelopeRead:
        # Short when it holds less than is owed (money was moved out); holding more, or a card paid beyond what was owed
        # (both below zero), is not.
        gap = max(owed - balance, ZERO)
        return EnvelopeRead(
            envelope_id=envelope_id, name=OWN_NAMES[CREDIT], balance=balance, short=gap > 0, to_cover=gap, owed=owed
        )

    def _move_line(self, f: Fill, envelope_id: UUID, names: dict[UUID, str]) -> EnvelopeLine:
        """A move of the person's as a line of one of its envelopes' registers (balance filled in later)."""
        incoming = f.to_id == envelope_id
        other = f.from_id if incoming else f.to_id
        kind = ("fill" if incoming else "take_back") if other is None else ("move_in" if incoming else "move_out")
        return EnvelopeLine(
            date=f.date,
            kind=kind,
            amount=f.amount if incoming else -f.amount,
            balance=ZERO,
            move_id=f.id,
            other_envelope_id=other,
            other_name=names.get(other) if other else None,
            note=f.note,
        )

    def _names(self, b: _Budget) -> dict[UUID, str]:
        """Every envelope's name a register may show: the person's and Credit Dues."""
        names = {e.id: e.name for e in b.envelopes.values()}
        if CREDIT in b.system:
            names[b.system[CREDIT]] = OWN_NAMES[CREDIT]
        return names

    def _credit_detail(self, envelope_id: UUID, as_of: date | None) -> EnvelopeDetailRead:
        """Credit Dues and its register: what each entry added to what is owed, each repayment, and the person's moves
        in and out."""
        b = self._budget(as_of)
        rows = self.er.credit_rows(b.as_of)
        entries = self.tr.read_many([row.transaction_id for row in rows if row.transaction_id is not None])
        moves = {f.id: f for f in b.fills}
        names = self._names(b)
        lines: list[EnvelopeLine] = []
        running = ZERO
        for row in rows:
            running += row.amount
            if row.transaction_id is None:
                line = self._move_line(moves[row.move_id], envelope_id, names)
                line.balance = running
                lines.append(line)
                continue
            entry = entries.get(row.transaction_id)
            lines.append(
                EnvelopeLine(
                    date=row.date,
                    kind="reserved" if row.amount > 0 else "repaid",
                    amount=row.amount,
                    balance=running,
                    transaction_id=row.transaction_id,
                    payee=entry.payee if entry else None,
                    note=entry.comment if entry is not None and not entry.payee else None,
                )
            )
        return EnvelopeDetailRead(
            envelope=self._credit_read(envelope_id, running, self.er.credit_owed(b.as_of)),
            currency=self.accounts.currency().code,
            system=True,
            lines=lines[::-1],
        )

    def credit(self, as_of: date | None = None) -> EnvelopeRead:
        """Credit Dues as it is on a day, shown or not."""
        day = as_of or local_today()
        credit_id = self.er.system()[CREDIT]
        return self._credit_read(credit_id, self.er.balances(day)[credit_id], self.er.credit_owed(day))

    def credit_id(self) -> UUID | None:
        return self.er.system().get(CREDIT)

    def _envelope(self, envelope_id: UUID) -> Envelope:
        found = self.er.envelope(envelope_id)
        if found is None:
            raise EnvelopeError("envelope not found!")
        return found

    def _movable(self, envelope_id: UUID) -> tuple[str, bool]:
        """An envelope money may be moved into or out of, as (its name, whether it is closed): the person's, or Credit
        Dues (2026-12-23)."""
        if envelope_id == self.credit_id():
            return OWN_NAMES[CREDIT], False
        envelope = self._envelope(envelope_id)
        return envelope.name, envelope.closed_on is not None

    def detail(self, envelope_id: UUID, as_of: date | None = None) -> EnvelopeDetailRead:
        """One envelope (Credit Dues too) and its register, newest first, with what was in it after each line."""
        if envelope_id == self.credit_id():
            return self._credit_detail(envelope_id, as_of)
        envelope = self._envelope(envelope_id)
        b = self._budget(as_of)
        names = self._names(b)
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
            events.append((f.date, n, self._move_line(f, envelope.id, names)))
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
        balance = b.balances[envelope.id]
        return EnvelopeDetailRead(
            envelope=self._read(envelope, b, balance),
            currency=self.accounts.currency().code,
            lines=[line for _, _, line in reversed(events)],
        )

    def has_budget_accounts(self) -> bool:
        return any(budgeted(a) for a in self.accounts.ar.list())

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
        day = max(when, local_today())
        held = self._held(envelope_id, day)
        if envelope_id == self.credit_id():
            held -= self.er.credit_owed(day)  # only what it holds above what is owed is spare
        if amount > held:
            name, _ = self._movable(envelope_id)
            raise EnvelopeError(
                f"'{name}' holds only {max(held, ZERO):f}: taking {amount:f} would leave it short "
                "(say so to do it anyway)!"
            )

    @staticmethod
    def _move_read(move: Fill) -> EnvelopeMoveRead:
        return EnvelopeMoveRead(
            id=move.id,
            date=move.date,
            from_envelope_id=move.from_id,
            to_envelope_id=move.to_id,
            amount=move.amount,
            note=move.note,
        )

    def move(self, data: EnvelopeMoveCreate, move_id: UUID | None = None) -> EnvelopeMoveRead:
        """Fill an envelope (from Unallocated), move money between two, or take it back to Unallocated. `move_id` is
        the id a phone already gave it."""
        if data.from_envelope_id is None and data.to_envelope_id is None:
            raise EnvelopeError("choose an envelope to move money into or out of!")
        if data.from_envelope_id == data.to_envelope_id:
            raise EnvelopeError("choose two different envelopes!")
        for envelope_id in (data.from_envelope_id, data.to_envelope_id):
            if envelope_id is not None:
                name, closed = self._movable(envelope_id)
                if closed and envelope_id == data.to_envelope_id:
                    raise EnvelopeError(f"'{name}' is closed: reopen it to put money in!")
        self._check_amount(data.amount)
        when = data.date or local_today()
        self._check_room(data.from_envelope_id, data.amount, when, data.allow_short)
        [move] = self.er.add_fills(
            [NewFill(when, data.from_envelope_id, data.to_envelope_id, data.amount, data.note, move_id)]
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
            name, closed = self._movable(envelope_id)
            if closed:
                raise EnvelopeError(f"'{name}' is closed: reopen it to put money in!")
            self._check_amount(amount)
        made = self.er.add_fills(NewFill(when, None, envelope_id, amount) for envelope_id, amount in wanted.items())
        self.er.db.commit()
        return [self._move_read(m) for m in made]

    # ---- the envelopes themselves ----------------------------------------------------------------

    @staticmethod
    def info(envelope: Envelope) -> EnvelopeInfo:
        return EnvelopeInfo(
            id=envelope.id,
            name=envelope.name,
            details=envelope.details,
            closed=envelope.closed_on is not None,
        )

    def get(self, envelope_id: UUID) -> EnvelopeInfo:
        return self.info(self._envelope(envelope_id))

    def _check_name_free(self, name: str, exclude: UUID | None = None) -> None:
        wanted = name.casefold()
        for key in (UNALLOCATED, CREDIT):  # finode's own, shown to the person (Inflow and Outflow never are)
            if wanted == OWN_NAMES[key].casefold():
                raise EnvelopeError(f"'{OWN_NAMES[key]}' is finode's own envelope: choose another name!")
        for other in self.er.envelopes():
            if other.id != exclude and other.name.casefold() == wanted:
                raise EnvelopeError(f"you already have an envelope called '{other.name}'!")

    def has(self, envelope_id: UUID) -> bool:
        return self.er.envelope(envelope_id) is not None

    def same(self, data: EnvelopeCreate) -> UUID | None:
        """The person's open envelope of the same name (capitals aside), if there is one."""
        wanted = data.name.casefold()
        return next((e.id for e in self.er.envelopes() if e.closed_on is None and e.name.casefold() == wanted), None)

    def create(self, data: EnvelopeCreate, envelope_id: UUID | None = None) -> EnvelopeInfo:
        try:
            ensure_room(len(self.er.envelopes()), settings.max_categories, "envelopes")
        except ValueError as e:
            raise EnvelopeError(str(e)) from None
        self._check_name_free(data.name)
        made = self.er.add_envelope(
            Envelope(
                id=envelope_id or uuid4(),
                user_id=self.er.uid,
                book_id=self.er.book_id(),
                name=data.name,
                details=data.details,
            )
        )
        self.er.db.commit()
        return self.info(made)

    def update(self, envelope_id: UUID, data: EnvelopeUpdate) -> EnvelopeInfo:
        """Rename it, or change its note."""
        envelope = self._envelope(envelope_id)
        if data.name is not None and data.name != envelope.name:
            self._check_name_free(data.name, exclude=envelope_id)
            envelope.name = data.name
        if "details" in data.model_fields_set:
            envelope.details = data.details
        self.er.save_envelope(envelope)
        self.er.db.commit()
        return self.info(envelope)

    def close(self, envelope_id: UUID, today: date | None = None, move_id: UUID | None = None) -> EnvelopeInfo:
        """No longer offered, history kept. What is left in it goes back to Unallocated (a take-back dated today); a
        short envelope stays short until covered. `move_id` is the id a phone already gave the take-back."""
        envelope = self._envelope(envelope_id)
        if envelope.closed_on is None:
            today = today or local_today()
            held = self._held(envelope_id, today)
            if held > 0:
                self.er.add_fills([NewFill(today, envelope_id, None, held, "Closed", move_id)])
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

    def delete(
        self, envelope_id: UUID, today: date | None = None, move_id: UUID | None = None
    ) -> tuple[str, EnvelopeInfo]:
        """Remove an envelope nothing ever went into or out of; one with history is closed instead. Returns
        ("deleted" or "closed", the envelope)."""
        envelope = self._envelope(envelope_id)
        if self.er.uses(envelope_id):
            return "closed", self.close(envelope_id, today, move_id)
        before = self.info(envelope)
        self.er.delete_envelope(envelope)
        self.er.db.commit()
        return "deleted", before

    def merge(self, source: UUID, target: UUID, dry_run: bool = False) -> EnvelopeMergeResult:
        """Make one envelope part of another: its balance (a short one's shortfall too), fills, moves and spending become
        the other's, which keeps its own name and note, and it is deleted. Unallocated and the books do
        not change. All or nothing, and it cannot be undone."""
        origin, into = self._envelope(source), self._envelope(target)
        if source == target:
            raise EnvelopeError("an envelope cannot be merged into itself!")
        if into.closed_on is not None:
            raise EnvelopeError(f"'{into.name}' is closed: reopen it first!")
        balances = self.er.balances(local_today())
        fills = [{f.from_id, f.to_id} for f in self.er.fills() if source in (f.from_id, f.to_id)]
        between = sum(1 for sides in fills if target in sides)
        result = EnvelopeMergeResult(
            dry_run=dry_run,
            merged=not dry_run,
            source=origin.name,
            into=into.name,
            balance_moved=balances[source],
            into_balance=balances[target],
            balance_after=balances[source] + balances[target],
            entries_moved=len({t for t, envelope_id, _, _ in self.er.spend_rows() if envelope_id == source}),
            fills_moved=len(fills) - between,
            moves_dropped=between,
        )
        if dry_run:
            return result
        try:
            self.er.merge(source, target)
            self.er.delete_envelope(origin)
            self.er.db.commit()
        except Exception:
            self.er.db.rollback()
            raise
        return result

    # ---- an entry's split ------------------------------------------------------------------------

    def _splitter(self) -> EnvelopeSplit:
        return EnvelopeSplit(self.er, self.accounts.currency().decimals)

    def split(self, transaction_id: UUID) -> EnvelopeSplitRead:
        """How an entry's money that crossed the budget's edge is split across envelopes."""
        if self.tr.read(transaction_id) is None:
            raise EnvelopeError("transaction not found!")
        postings = self.tr.postings(transaction_id)
        flow = self._splitter().flow(postings)
        envelopes = self._envelopes()
        balances = self.er.balances(local_today())
        parts = [
            EnvelopePartRead(
                envelope_id=envelope_id,
                name=envelopes[envelope_id].name,
                amount=abs(amount),
                balance=balances[envelope_id],
            )
            for envelope_id, amount in self.er.spends_of([transaction_id]).get(transaction_id, [])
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
            dues=self.er.dues_paid(transaction_id) if flow == 0 else ZERO,
        )

    def choices(
        self, editing: TransactionRead | None = None, repeat: UUID | None = None
    ) -> tuple[list[tuple[UUID, str, Decimal]], list[EnvelopePart]]:
        """What the Add screen offers: the envelopes A to Z (id, name, what it holds without the entry being edited),
        closed ones only when that entry uses them, and the split it starts with (the entry's, or the repeated one's)."""
        source = editing.id if editing else repeat
        spends = self.er.spends_of([source]).get(source, []) if source is not None else []
        every = self.er.envelopes()
        offered = {e.id for e in every if e.closed_on is None}
        today = local_today()
        balances = self.er.balances(today)
        if editing is not None:
            offered |= {i for i, _ in spends}
            if editing.date <= today:
                for envelope_id, amount in spends:
                    balances[envelope_id] += amount
        parts = [EnvelopePart(envelope_id=i, amount=abs(amount)) for i, amount in spends if i in offered]
        names = {e.id: e.name.lower() for e in every}
        parts.sort(key=lambda p: (-p.amount, names[p.envelope_id]))
        return [(e.id, e.name, balances[e.id]) for e in every if e.id in offered], parts

    def set_split(self, transaction_id: UUID, parts: list[EnvelopePart]) -> EnvelopeSplitRead:
        """Make an entry's envelope split the given parts ([] takes it off), and save."""
        if self.tr.read(transaction_id) is None:
            raise EnvelopeError("transaction not found!")
        self.tr.repost(transaction_id, self._splitter().check(self.tr.postings(transaction_id), parts))
        self.tr.edits.note(transaction_id)
        self.er.db.commit()
        return self.split(transaction_id)

    def waiting(self, as_of: date | None = None) -> dict[UUID, Decimal]:
        """Entries since budgeting started whose money left the budget and is not all in envelopes: what is left of
        each, by entry."""
        return self._budget(as_of).waiting

    # ---- the two ledgers -------------------------------------------------------------------------

    def out_of_step(self) -> list[UUID]:
        """The entries whose move in the budget does not say what the books say they moved across its edge (none, unless
        something wrote entries around TransactionRepository). While there are none, Unallocated and the envelopes
        together hold exactly what the budget's accounts do."""
        return [e.transaction_id for e in self.er.out_of_step(self.tr.entry_moves())]
