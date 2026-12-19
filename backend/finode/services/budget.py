"""A month seen through the envelopes (docs/developer/envelopes.md): what was put into each envelope that month, what was
spent from it and what is in it at the month's end, read from the stored fills, moves and envelope spends for Home.
What is in no envelope (Unallocated) is worked out by services/envelope.py. Nothing here changes anything."""

import calendar
from datetime import date, timedelta
from decimal import Decimal
from uuid import UUID

from ..clock import FIRST_DAY, LAST_DAY, local_today
from ..models.account import Account
from ..models.transaction import PostingSide
from ..repositories import TransactionRepository
from ..repositories.envelope import EnvelopeRepository
from ..schemas.budget import BudgetLine, BudgetRead
from .account import AccountService
from .account_types import in_budget as budgeted
from .account_types import outside_type

ZERO = Decimal("0.00")


class BudgetError(ValueError): ...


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


def first_of_month(day: date) -> date:
    """The first day of a day's month, for dates already stored or checked (no range check)."""
    return day.replace(day=1)


def month_start(day: date | None) -> date:
    """The first day of the month a day is in (this month when empty). Months outside the calendar finode works in
    (clock.FIRST_DAY to LAST_DAY) are refused, so no sum or step to the next or previous month can run off its ends."""
    day = day or local_today()
    if not FIRST_DAY <= day <= LAST_DAY:
        raise BudgetError(f"{day:%b %Y} is outside the months finode works with!")
    return day.replace(day=1)


def month_end(month: date) -> date:
    return month.replace(day=calendar.monthrange(month.year, month.month)[1])


# Where Home's figures keep what left the budget in no envelope yet (it counts as spent, in no envelope's line).
UNFILED = UUID(int=0)


class BudgetService:
    """A month of the envelopes, worked out from the stored fills, moves and envelope spends.

    - *assigned* to an envelope in a month is what was put into it that month: fills and moves in, less moves out and
      what was taken back.
    - *activity* of an envelope in a month is what entries of that month spent from it (services/envelope_split.py;
      money given back counts down).
    - *available* is what is in the envelope at the month's end: everything put in up to then less everything spent.
      It carries on for ever: there is no monthly reset (the owner's choice, 2026-12-17), so an envelope spent below
      zero stays short until money is moved in.

    Money that left the budget and is in no envelope yet (`unfiled`) counts as spent in the month's total, in no line.
    Categories play no part (the owner's rule, 2026-12-19). The figures count entries up to the month's last day.
    """

    def __init__(self, accounts: AccountService, tr: TransactionRepository, er: EnvelopeRepository):
        self.accounts = accounts
        self.tr = tr
        self.er = er

    def view(self, month: date | None = None) -> BudgetRead:
        return self._compute(month)[0]

    def view_with_days(self, month: date | None = None) -> tuple[BudgetRead, dict[UUID, dict[date, Decimal]]]:
        """The month's budget and what each envelope spent on each day of the month and of the month before (Home's
        pace chart and its comparison with last month), from the same read of the books. What left the budget in no
        envelope is under `UNFILED`."""
        read, daily = self._compute(month)
        return read, daily

    def started(self) -> bool:
        """Whether money was ever put in an envelope."""
        return bool(self.er.list())

    def _compute(self, month: date | None) -> tuple[BudgetRead, dict[UUID, dict[date, Decimal]]]:
        month = month_start(month)
        through = month_end(month)
        today = local_today()
        if month == first_of_month(today):
            through = min(through, today)  # what is dated later this month is not here yet: the budget is as of today
        previous = first_of_month(month - timedelta(days=1))
        envelopes = {e.id: e for e in self.er.envelopes()}

        # What was put into each envelope in each month, and what was spent from it.
        put: dict[UUID, dict[date, Decimal]] = {}
        spent: dict[UUID, dict[date, Decimal]] = {}
        daily: dict[UUID, dict[date, Decimal]] = {}
        for move in self.er.list():
            if move.date > through:
                continue
            key = first_of_month(move.date)
            if move.to_envelope_id in envelopes:
                months = put.setdefault(move.to_envelope_id, {})
                months[key] = months.get(key, ZERO) + move.amount
            if move.from_envelope_id in envelopes:
                months = put.setdefault(move.from_envelope_id, {})
                months[key] = months.get(key, ZERO) - move.amount
        split: dict[UUID, Decimal] = {}
        for transaction_id, envelope_id, amount, when in self.er.spend_rows(through):
            split[transaction_id] = split.get(transaction_id, ZERO) + amount
            if envelope_id not in envelopes:
                continue
            months = spent.setdefault(envelope_id, {})
            months[first_of_month(when)] = months.get(first_of_month(when), ZERO) + amount
            if when >= previous:
                days = daily.setdefault(envelope_id, {})
                days[when] = days.get(when, ZERO) + amount

        # What left the budget in no envelope: each entry's outflow less its split.
        in_budget = {a.id for a in self.accounts.ar.list() if budgeted(a)}
        flows: dict[UUID, tuple[Decimal, date]] = {}
        for p in self.tr.posting_rows(through):
            if p.account_id in in_budget and p.date >= previous:
                flow, _ = flows.get(p.transaction_id, (ZERO, p.date))
                flows[p.transaction_id] = (flow + (p.amount if p.side == PostingSide.DEBIT else -p.amount), p.date)
        unfiled = ZERO
        for transaction_id, (flow, when) in flows.items():
            left = -flow - split.get(transaction_id, ZERO)
            if flow < 0 and left > 0:
                days = daily.setdefault(UNFILED, {})
                days[when] = days.get(when, ZERO) + left
                if when >= month:
                    unfiled += left

        lines: list[BudgetLine] = []
        for envelope in sorted(envelopes.values(), key=lambda e: e.name.lower()):
            ins, outs = put.get(envelope.id, {}), spent.get(envelope.id, {})
            assigned, activity = ins.get(month, ZERO), outs.get(month, ZERO)
            available = sum((v for k, v in ins.items() if k <= month), ZERO) - sum(
                (v for k, v in outs.items() if k <= month), ZERO
            )
            if envelope.closed_on is not None and not (assigned or activity or available):
                continue
            lines.append(
                BudgetLine(
                    envelope_id=envelope.id,
                    name=envelope.name,
                    icon=envelope.icon,
                    tint=envelope.tint,
                    assigned=assigned,
                    activity=activity,
                    available=available,
                )
            )
        read = BudgetRead(
            assigned=sum((line.assigned for line in lines), ZERO),
            activity=sum((line.activity for line in lines), ZERO) + unfiled,
            available=sum((line.available for line in lines), ZERO),
            unfiled=unfiled,
            lines=lines,
        )
        return read, daily
