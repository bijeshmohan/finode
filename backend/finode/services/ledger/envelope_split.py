"""How an entry's money that crossed the budget's edge is split across envelopes
(docs/developer/categories-and-envelopes.md).

The budget's accounts are Cash and Credit, a person's accounts of those types included (`account_types.in_budget`). What an entry moved
across their edge is its **budget flow**: the sum of its lines on them, debits counted up and credits down. Below zero
money left the budget (spending, a SIP, an EMI, a bill paid for a friend's share of nothing); above zero it came in
(a salary, a refund, money taken out of a fund). An entry wholly inside (paying the card from the bank) or wholly
outside (interest added to a loan) has none.

An entry with a flow may be split across envelopes, each part with an amount. Money that left is spent from the
envelopes named (stored positive); money that came in lands in Unallocated unless the person names envelopes it goes
back to (stored negative). The parts never add up to more than the flow. In the budget ledger they are the legs of the
entry's move, with Outflow or Inflow on the other side and the rest from (or into) Unallocated
(repositories/envelope.py). Nothing here touches categories: the two are unrelated (the owner's rule, 2026-12-19).
"""

from collections.abc import Collection, Iterable, Sequence
from datetime import date
from decimal import Decimal
from typing import Protocol
from uuid import UUID

from ...models.account import Account
from ...models.transaction import PostingSide
from ...repositories.envelope import EnvelopeRepository
from ...schemas.envelope import EnvelopePart
from .account_types import in_budget, outside_type
from .splits import split

ZERO = Decimal(0)


class EnvelopeError(ValueError): ...


class _Line(Protocol):
    """A line as stored (Posting) or as sent (PostingCreate, its account filled in)."""

    @property
    def account_id(self) -> UUID | None: ...
    @property
    def side(self) -> PostingSide: ...
    @property
    def amount(self) -> Decimal: ...


def budget_flow(postings: Iterable[_Line], budget_accounts: set[UUID]) -> Decimal:
    """What an entry moved across the budget's edge: below zero out of the budget, above zero into it."""
    flow = ZERO
    for p in postings:
        if p.account_id in budget_accounts:
            flow += p.amount if p.side == PostingSide.DEBIT else -p.amount
    return flow


def _money(amount: Decimal) -> str:
    return f"{amount.normalize():f}"


class EnvelopeSplit:
    def __init__(self, er: EnvelopeRepository, places: int):
        self.er = er
        self.places = places

    def flow(self, postings: Iterable[_Line]) -> Decimal:
        return budget_flow(postings, self.er.budget_accounts())

    def check(
        self, postings: Sequence[_Line], parts: list[EnvelopePart], keep: Collection[UUID] = frozenset()
    ) -> list[tuple[UUID, Decimal]]:
        """The parts as they would be stored (signed), or a refusal: called before anything is written. `keep` are the
        envelopes the entry already uses, which may be closed by now."""
        flow = self.flow(postings)
        merged: dict[UUID, Decimal] = {}
        for part in parts:
            merged[part.envelope_id] = merged.get(part.envelope_id, ZERO) + part.amount
        if merged and flow == 0:
            raise EnvelopeError(
                "this entry moves no money into or out of the budget, so no envelope pays for it or gets it back!"
            )
        envelopes = {e.id: e for e in self.er.envelopes()}
        for envelope_id, amount in merged.items():
            envelope = envelopes.get(envelope_id)
            if envelope is None:
                raise EnvelopeError("envelope not found!")
            if envelope.closed_on is not None and envelope_id not in keep:
                raise EnvelopeError(f"'{envelope.name}' is closed: reopen it to use it!")
            if amount <= 0:
                raise EnvelopeError("an envelope's part must be more than zero!")
            exponent = amount.normalize().as_tuple().exponent
            if isinstance(exponent, int) and -exponent > self.places:
                raise EnvelopeError(f"amounts can have at most {self.places} decimal places!")
        total = sum(merged.values(), ZERO)
        if total > abs(flow):
            what = "leaves" if flow < 0 else "comes into"
            raise EnvelopeError(
                f"the envelopes hold {_money(total)} but only {_money(abs(flow))} {what} the budget in this entry!"
            )
        sign = 1 if flow < 0 else -1
        return [(envelope_id, amount * sign) for envelope_id, amount in merged.items()]

    def recheck(self, transaction_id: UUID, postings: Sequence[_Line]) -> bool:
        """Before an entry's lines change: whether its split must go (no money crosses the budget's edge any more, or
        it now crosses the other way); a split bigger than what will cross is refused. Nothing is written."""
        spends = self.er.spends_of([transaction_id]).get(transaction_id, [])
        if not spends:
            return False
        flow = self.flow(postings)
        total = sum((amount for _, amount in spends), ZERO)
        if flow == 0 or (flow < 0) != (total > 0):
            return True
        if abs(total) > abs(flow):
            what = "leaves" if flow < 0 else "comes into"
            raise EnvelopeError(
                f"the envelopes hold {_money(abs(total))} of this entry but only {_money(abs(flow))} {what} the "
                "budget now: change the envelope split too!"
            )
        return False

    def shrunk(self, transaction_id: UUID, postings: Sequence[_Line]) -> list[EnvelopePart] | None:
        """An entry's split cut down in proportion to what crosses now, when that is less than the envelopes hold:
        sharing a bill leaves only the owner's share to pay for. None when the split still fits (or there is none)."""
        spends = self.er.spends_of([transaction_id]).get(transaction_id, [])
        flow = self.flow(postings)
        held = sum((amount for _, amount in spends), ZERO)
        if flow == 0 or (flow < 0) != (held > 0) or abs(held) <= abs(flow):
            return None
        amounts = split(abs(flow), "shares", [abs(amount) for _, amount in spends], self.places)
        return [
            EnvelopePart(envelope_id=envelope_id, amount=amount)
            for (envelope_id, _), amount in zip(spends, amounts, strict=True)
            if amount > 0
        ]


def mixed_shares(
    postings: list, by_id: dict[UUID, Account], in_budget: set[UUID], books: set[UUID], places: int
) -> tuple[dict[int, Decimal], set[int]]:
    """An expense or an income that also touches a Reserve or a Loan (a salary paid partly into EPF, a bill paid partly
    from a fixed deposit) counts in the budget only for the part that entered or left Cash and Credit (2026-12-15, the
    owner's choice): its Expenses and Income lines are scaled to that part, and its Reserve or Loan lines count for
    nothing. Returns, by position in `postings`, the scaled value (debit positive) of each such Expenses or Income line,
    and the positions of the outside lines to leave out."""
    entries: dict[UUID, list[int]] = {}
    for index, p in enumerate(postings):
        entries.setdefault(p.transaction_id, []).append(index)
    scaled: dict[int, Decimal] = {}
    ignored: set[int] = set()
    unit = Decimal(1).scaleb(-places)
    for positions in entries.values():
        lines = [i for i in positions if postings[i].account_id in books]
        outside = [i for i in positions if (a := by_id.get(postings[i].account_id)) is not None and outside_type(a)]
        if not lines or not outside or not any(postings[i].account_id in in_budget for i in positions):
            continue
        ignored.update(outside)

        def signed(i: int) -> Decimal:
            return postings[i].amount if postings[i].side == PostingSide.DEBIT else -postings[i].amount

        net = sum((signed(i) for i in positions if postings[i].account_id in in_budget), ZERO)
        total = sum((signed(i) for i in lines), ZERO)
        if total == 0:
            continue
        share = min(Decimal(1), max(ZERO, -net / total))
        left = (total * share).quantize(unit)
        for n, i in enumerate(lines):
            value = left if n == len(lines) - 1 else (signed(i) * share).quantize(unit)
            scaled[i] = value
            left -= value
    return scaled, ignored


def spends_from_categories(
    postings: list, accounts: list, envelope_of: dict[UUID, UUID], started: date | None, places: int
) -> dict[tuple[UUID, UUID], Decimal]:
    """What each envelope counted as spent in each entry when an envelope was a spending category (before 2026-12-19),
    by (entry, envelope): for each entry that touches a budget account, dated on or after the first fill, the lines
    outside the budget in each category (scaled to the part that crossed Cash and Credit, `mixed_shares`).
    Migration b9d1f3a5c7e0 did the same to the books; a restore of an older file does it to the file's."""
    if started is None:
        return {}
    by_id = {a.id: a for a in accounts}
    budget_accounts = {a.id for a in accounts if in_budget(a)}
    books = {a.id for a in accounts if a.parent_id is None and a.name in ("Expenses", "Income")}
    touching = {p.transaction_id for p in postings if p.account_id in budget_accounts}
    scaled, ignored = mixed_shares(postings, by_id, budget_accounts, books, places)
    found: dict[tuple[UUID, UUID], Decimal] = {}
    for index, p in enumerate(postings):
        envelope_id = envelope_of.get(p.category_id) if p.category_id is not None else None
        if (
            envelope_id is None
            or p.account_id in budget_accounts
            or p.transaction_id not in touching
            or index in ignored
            or p.date < started
        ):
            continue
        key = (p.transaction_id, envelope_id)
        found[key] = found.get(key, ZERO) + scaled.get(index, p.amount if p.side == PostingSide.DEBIT else -p.amount)
    return {k: v for k, v in found.items() if v != 0}
