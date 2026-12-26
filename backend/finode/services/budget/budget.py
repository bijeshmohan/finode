"""A month seen through the envelopes (docs/developer/reference/budget.md): what was put into each envelope that month,
what was spent from it and what is in it at the month's end, read from the budget ledger's moves for Home. Balances now, and
Unallocated, are services/budget/envelope.py. Nothing here changes anything."""

import calendar
from datetime import date, timedelta
from decimal import Decimal
from uuid import UUID

from ...clock import FIRST_DAY, LAST_DAY, local_today
from ...repositories.envelope import EnvelopeRepository
from ...schemas.budget import BudgetLine, BudgetRead

ZERO = Decimal("0.00")


class BudgetError(ValueError): ...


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
    """A month of the envelopes, worked out from the budget ledger's moves.

    - *assigned* to an envelope in a month is what was put into it that month: fills and moves in, less moves out and
      what was taken back.
    - *activity* of an envelope in a month is what entries of that month spent from it (services/ledger/envelope_split.py;
      money given back counts down).
    - *available* is what is in the envelope at the month's end: everything put in up to then less everything spent.
      It carries on for ever: there is no monthly reset (the owner's choice, 2026-12-17), so an envelope spent below
      zero stays short until money is moved in.

    Money that left the budget and is in no envelope yet (`unfiled`) counts as spent in the month's total, in no line.
    Categories play no part (the owner's rule, 2026-12-19). The figures count entries up to the month's last day.
    """

    def __init__(self, er: EnvelopeRepository):
        self.er = er

    def view_with_days(self, month: date | None = None) -> tuple[BudgetRead, dict[UUID, dict[date, Decimal]]]:
        """The month's budget and what each envelope spent on each day of the month and of the month before (Home's
        pace chart and its comparison with last month), from the same read of the books. What left the budget in no
        envelope is under `UNFILED`."""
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
        for move in self.er.fills(through):
            key = first_of_month(move.date)
            if move.to_id in envelopes:
                months = put.setdefault(move.to_id, {})
                months[key] = months.get(key, ZERO) + move.amount
            if move.from_id in envelopes:
                months = put.setdefault(move.from_id, {})
                months[key] = months.get(key, ZERO) - move.amount
        for _, envelope_id, amount, when in self.er.spend_rows(through):
            months = spent.setdefault(envelope_id, {})
            months[first_of_month(when)] = months.get(first_of_month(when), ZERO) + amount
            if when >= previous:
                days = daily.setdefault(envelope_id, {})
                days[when] = days.get(when, ZERO) + amount

        # What left the budget in no envelope: what came out of Unallocated for it.
        unfiled = ZERO
        for left, when in self.er.unfiled(through).values():
            if when >= previous:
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

    def started(self) -> bool:
        """Whether money was ever put in an envelope."""
        return bool(self.er.fills())
