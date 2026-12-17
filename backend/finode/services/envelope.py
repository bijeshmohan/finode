"""Classic envelopes (docs/developer/envelopes.md): each spending category is an envelope, an account outside the ledger
with a balance that carries forward for ever. Money gets in by dated fills and moves (`envelope_moves`) and leaves when
it is spent; Unallocated is what the budget's accounts hold beyond what is in the envelopes. Nothing here posts to the
books, and everything but the fills and moves is worked out from them on demand.

Until the apps move to envelopes, each row of the monthly plan (`budget_allocations`) also counts as a fill (or, when
negative, a take-back) on the first day of its month, so the Budgets page and the envelopes never disagree on what was
put in.
"""

from collections.abc import Iterable
from dataclasses import dataclass, field
from datetime import date
from decimal import Decimal
from uuid import UUID

from ..clock import local_today
from ..models.category import BudgetCategory
from ..models.envelope import EnvelopeMove
from ..models.transaction import PostingSide
from ..repositories import BudgetRepository, CategoryRepository, TransactionRepository
from ..repositories.envelope import EnvelopeRepository
from ..schemas.envelope import (
    EnvelopeDetailRead,
    EnvelopeLast,
    EnvelopeLine,
    EnvelopeMoveCreate,
    EnvelopeMoveRead,
    EnvelopeMoveUpdate,
    EnvelopeRead,
    EnvelopesRead,
)
from .account import AccountService
from .account_types import in_budget as budgeted
from .budget import mixed_shares
from .transaction import decimal_places

ZERO = Decimal("0.00")


class EnvelopeError(ValueError): ...


@dataclass
class _Fill:
    """A fill or move as the envelopes count it: a stored move, or a month's plan row read as one."""

    date: date
    from_id: UUID | None
    to_id: UUID | None
    amount: Decimal
    move_id: UUID | None = None
    note: str | None = None


@dataclass
class _Spend:
    date: date
    category_id: UUID
    transaction_id: UUID
    amount: Decimal  # positive: spent; negative: a refund


@dataclass
class _Books:
    as_of: date
    cash: Decimal
    fills: list[_Fill]
    spends: list[_Spend]
    started: date | None
    categories: dict[UUID, BudgetCategory] = field(default_factory=dict)


class EnvelopeService:
    def __init__(
        self, accounts: AccountService, tr: TransactionRepository, br: BudgetRepository, er: EnvelopeRepository
    ):
        self.accounts = accounts
        self.tr = tr
        self.br = br
        self.er = er
        self.cr = CategoryRepository(er.db, er.uid)

    # ---- reading ---------------------------------------------------------------------------------

    def _envelopes(self) -> dict[UUID, BudgetCategory]:
        """Every spending category but Uncategorised (spending nobody filed is in no envelope: it lowers Unallocated)."""
        return {c.id: c for c in self.cr.list() if c.kind == "spending" and c.system_key is None}

    def _fills(self, as_of: date) -> list[_Fill]:
        fills = [
            _Fill(m.date, m.from_category_id, m.to_category_id, m.amount, m.id, m.note)
            for m in self.er.list()
            if m.date <= as_of
        ]
        for row in self.br.list(up_to=as_of):
            if row.amount > 0:
                fills.append(_Fill(row.month, None, row.category_id, row.amount))
            elif row.amount < 0:
                fills.append(_Fill(row.month, row.category_id, None, -row.amount))
        fills.sort(key=lambda f: f.date)
        return fills

    def _books(self, as_of: date | None) -> _Books:
        as_of = as_of or local_today()
        envelopes = self._envelopes()
        fills = self._fills(as_of)
        started = fills[0].date if fills else None

        accounts = self.accounts.ar.list()
        by_id = {a.id: a for a in accounts}
        in_budget = {a.id for a in accounts if budgeted(a)}
        books = {a.id for a in accounts if a.parent_id is None and a.name in ("Expenses", "Income")}
        postings = self.tr.posting_rows(as_of)
        touching = {p.transaction_id for p in postings if p.account_id in in_budget}
        scaled, ignored = mixed_shares(postings, by_id, in_budget, books, self.accounts.currency().decimals)

        cash = ZERO
        spends: list[_Spend] = []
        for index, p in enumerate(postings):
            signed = p.amount if p.side == PostingSide.DEBIT else -p.amount
            if p.account_id in in_budget:
                cash += signed
                continue
            if (
                p.category_id in envelopes
                and p.transaction_id in touching
                and index not in ignored
                and started is not None
                and p.date >= started
            ):
                spends.append(_Spend(p.date, p.category_id, p.transaction_id, scaled.get(index, signed)))
        return _Books(as_of, cash, fills, spends, started, envelopes)

    @staticmethod
    def _balances(b: _Books) -> dict[UUID, Decimal]:
        balance = dict.fromkeys(b.categories, ZERO)
        for f in b.fills:
            if f.to_id in balance:
                balance[f.to_id] += f.amount
            if f.from_id in balance:
                balance[f.from_id] -= f.amount
        for s in b.spends:
            balance[s.category_id] -= s.amount
        return balance

    def _read(self, category: BudgetCategory, b: _Books, balance: Decimal) -> EnvelopeRead:
        fills = [f for f in b.fills if f.to_id == category.id and f.from_id is None]
        last_fill = fills[-1] if fills else None
        spends = [s for s in b.spends if s.category_id == category.id and s.amount > 0]
        last_spend = spends[-1] if spends else None
        last: EnvelopeLast | None = None
        if last_spend is not None and (last_fill is None or last_spend.date >= last_fill.date):
            last = EnvelopeLast(kind="spend", amount=last_spend.amount, date=last_spend.date)
        elif last_fill is not None:
            last = EnvelopeLast(kind="fill", amount=last_fill.amount, date=last_fill.date)
        return EnvelopeRead(
            category_id=category.id,
            name=category.name,
            icon=category.icon,
            tint=category.tint,
            balance=balance,
            short=balance < 0,
            last_fill=last_fill.amount if last_fill else None,
            last=last,
            closed=category.closed_on is not None,
        )

    def view(self, as_of: date | None = None) -> EnvelopesRead:
        """Every envelope with what is in it, and Unallocated. Short envelopes first (most short first), then the rest
        by balance, biggest first; a closed envelope only while something is in it."""
        b = self._books(as_of)
        balances = self._balances(b)
        rows = [
            self._read(c, b, balances[c.id])
            for c in b.categories.values()
            if c.closed_on is None or balances[c.id] != 0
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
        )

    def _envelope(self, category_id: UUID) -> BudgetCategory:
        found = self._envelopes().get(category_id)
        if found is not None:
            return found
        category = self.cr.read(category_id)
        if category is None:
            raise EnvelopeError("envelope not found!")
        raise EnvelopeError(f"'{category.name}' is not an envelope: only spending can be put in envelopes!")

    def detail(self, category_id: UUID, as_of: date | None = None) -> EnvelopeDetailRead:
        """One envelope and its register, newest first, with what was in it after each line."""
        category = self._envelope(category_id)
        b = self._books(as_of)
        names = {c.id: c.name for c in b.categories.values()}
        mine = [s for s in b.spends if s.category_id == category.id]
        entries = self.tr.read_many(list({s.transaction_id for s in mine}))
        # One line per entry: an entry with several lines in this envelope shows their total.
        per_entry: dict[UUID, _Spend] = {}
        for s in mine:
            if s.transaction_id in per_entry:
                per_entry[s.transaction_id].amount += s.amount
            else:
                per_entry[s.transaction_id] = _Spend(s.date, s.category_id, s.transaction_id, s.amount)

        events: list[tuple[date, int, EnvelopeLine]] = []
        for n, f in enumerate(b.fills):
            if category.id not in (f.from_id, f.to_id):
                continue
            incoming = f.to_id == category.id
            other = f.from_id if incoming else f.to_id
            kind = ("fill" if incoming else "take_back") if other is None else ("move_in" if incoming else "move_out")
            line = EnvelopeLine(
                date=f.date,
                kind=kind,
                amount=f.amount if incoming else -f.amount,
                balance=ZERO,
                move_id=f.move_id,
                other_category_id=other,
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
        balance = self._balances(b)[category.id]
        return EnvelopeDetailRead(
            envelope=self._read(category, b, balance),
            currency=self.accounts.currency().code,
            lines=[line for _, _, line in reversed(events)],
        )

    def has_budget_accounts(self) -> bool:
        return any(budgeted(a) for a in self.accounts.ar.list())

    def started(self) -> bool:
        return bool(self.er.list()) or bool(self.br.list())

    # ---- fills and moves -------------------------------------------------------------------------

    def _check_amount(self, amount: Decimal) -> None:
        currency = self.accounts.currency()
        if amount <= 0:
            raise EnvelopeError("the amount must be positive!")
        if decimal_places(amount) > currency.decimals:
            raise EnvelopeError(f"{currency.code} amounts can have at most {currency.decimals} decimal places!")

    def _check_room(self, category_id: UUID | None, amount: Decimal, when: date, allow_short: bool) -> None:
        """Taking more out of an envelope than it holds on the day makes it short: only when asked to."""
        if category_id is None or allow_short:
            return
        held = self._balances(self._books(max(when, local_today())))[category_id]
        if amount > held:
            name = self._envelope(category_id).name
            raise EnvelopeError(
                f"'{name}' holds only {max(held, ZERO):f}: taking {amount:f} would leave it short "
                "(say so to do it anyway)!"
            )

    def _move_read(self, move: EnvelopeMove) -> EnvelopeMoveRead:
        return EnvelopeMoveRead(
            id=move.id,
            date=move.date,
            from_category_id=move.from_category_id,
            to_category_id=move.to_category_id,
            amount=move.amount,
            note=move.note,
        )

    def move(self, data: EnvelopeMoveCreate) -> EnvelopeMoveRead:
        """Fill an envelope (from Unallocated), move money between two, or take it back to Unallocated."""
        if data.from_category_id is None and data.to_category_id is None:
            raise EnvelopeError("choose an envelope to move money into or out of!")
        if data.from_category_id == data.to_category_id:
            raise EnvelopeError("choose two different envelopes!")
        for category_id in (data.from_category_id, data.to_category_id):
            if category_id is not None:
                envelope = self._envelope(category_id)
                if envelope.closed_on is not None and category_id == data.to_category_id:
                    raise EnvelopeError(f"'{envelope.name}' is closed: reopen it to put money in!")
        self._check_amount(data.amount)
        when = data.date or local_today()
        self._check_room(data.from_category_id, data.amount, when, data.allow_short)
        move = self.er.add(
            EnvelopeMove(
                user_id=self.er.uid,
                date=when,
                from_category_id=data.from_category_id,
                to_category_id=data.to_category_id,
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
        for category_id, amount in wanted.items():
            envelope = self._envelope(category_id)
            if envelope.closed_on is not None:
                raise EnvelopeError(f"'{envelope.name}' is closed: reopen it to put money in!")
            self._check_amount(amount)
        made = [
            self.er.add(EnvelopeMove(user_id=self.er.uid, date=when, to_category_id=category_id, amount=amount))
            for category_id, amount in wanted.items()
        ]
        self.er.db.commit()
        return [self._move_read(m) for m in made]

    def _own(self, move_id: UUID) -> EnvelopeMove:
        move = self.er.read(move_id)
        if move is None:
            raise EnvelopeError("move not found!")
        return move

    def update_move(self, move_id: UUID, data: EnvelopeMoveUpdate) -> EnvelopeMoveRead:
        move = self._own(move_id)
        if data.amount is not None:
            self._check_amount(data.amount)
            more = data.amount - move.amount
            if more > 0:
                self._check_room(move.from_category_id, more, data.date or move.date, data.allow_short)
            move.amount = data.amount
        if data.date is not None:
            move.date = data.date
        if "note" in data.model_fields_set:
            move.note = data.note
        self.er.db.add(move)
        self.er.db.commit()
        return self._move_read(move)

    def delete_move(self, move_id: UUID) -> None:
        self.er.delete(self._own(move_id))
        self.er.db.commit()

    def moves(self) -> Iterable[EnvelopeMoveRead]:
        return [self._move_read(m) for m in self.er.list()]
