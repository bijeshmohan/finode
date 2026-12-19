"""A month seen through the envelopes (docs/developer/envelopes.md): what was put into each envelope that month, what was
spent from it and what is in it at the month's end. Only the fills and moves are stored (`envelope_moves`,
services/envelope.py); this reads them with the books for Home and a category's page. What is in no envelope
(Unallocated) is worked out by services/envelope.py. Nothing here changes anything."""

import calendar
from datetime import date, timedelta
from decimal import Decimal
from uuid import UUID

from ..clock import FIRST_DAY, LAST_DAY, local_today
from ..models.account import Account
from ..models.category import BudgetCategory
from ..models.transaction import PostingSide
from ..repositories import CategoryRepository, TransactionRepository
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


class BudgetService:
    """A month of the envelopes, worked out from the ledger and the stored fills and moves.

    - *assigned* to an envelope in a month is what was put into it that month: fills and moves in, less moves out and
      what was taken back.
    - *activity* of a category in a month is what was posted to it in transactions that touch a budget account (every
      Cash and Credit account and every person's account, services/account_types.in_budget; a bill a friend paid for
      you is spending on its day, as a card's would be), from the first fill on.
    - *available* is what is in the envelope at the month's end: everything put in up to then less everything spent.
      It carries on for ever: there is no monthly reset (the owner's choice, 2026-12-17), so an envelope spent below
      zero stays short until money is moved in.

    Uncategorised (spending nobody filed yet) is in no envelope: it has activity but nothing available. The figures are
    in the user's currency and count entries up to the month's last day.
    """

    def __init__(self, accounts: AccountService, tr: TransactionRepository, er: EnvelopeRepository):
        self.accounts = accounts
        self.tr = tr
        self.er = er
        self.cr = CategoryRepository(er.db, er.uid)

    # ---- reading ---------------------------------------------------------------------------------

    def _categories(self) -> dict[UUID, BudgetCategory]:
        """The spending categories (earning ones are not budgeted), closed ones too."""
        return {c.id: c for c in self.cr.list() if c.kind == "spending"}

    def view(self, month: date | None = None) -> BudgetRead:
        return self._compute(month)[0]

    def view_with_days(self, month: date | None = None) -> tuple[BudgetRead, dict[UUID, dict[date, Decimal]]]:
        """The month's budget and what each category spent on each day of the month and of the month before (Home's
        pace chart and its comparison with last month), from the same read of the books."""
        read, _, daily = self._compute(month)
        return read, daily

    def started(self) -> bool:
        """Whether money was ever put in an envelope."""
        return bool(self.er.list())

    def _compute(
        self, month: date | None
    ) -> tuple[BudgetRead, dict[UUID, tuple[Decimal, Decimal, Decimal]], dict[UUID, dict[date, Decimal]]]:
        month = month_start(month)
        through = month_end(month)
        today = local_today()
        if month == first_of_month(today):
            through = min(through, today)  # what is dated later this month is not here yet: the budget is as of today
        currency = self.accounts.currency()
        accounts = self.accounts.ar.list()
        by_id = {a.id: a for a in accounts}
        categories = self._categories()

        in_budget = {a.id for a in accounts if budgeted(a)}

        touching: set[UUID] = set()
        postings = self.tr.posting_rows(through)
        for p in postings:
            if p.account_id in in_budget:
                touching.add(p.transaction_id)

        # What was put into each envelope on each day: fills and moves in, less moves out and take-backs.
        envelopes = {c for c, category in categories.items() if category.system_key is None}
        flows: list[tuple[date, UUID, Decimal]] = []
        for move in self.er.list():
            if move.to_category_id in envelopes:
                flows.append((move.date, move.to_category_id, move.amount))
            if move.from_category_id in envelopes:
                flows.append((move.date, move.from_category_id, -move.amount))
        # Budgeting starts with the first fill: earlier spending is still shown, but comes out of no envelope.
        start = min((day for day, _, _ in flows), default=None)
        previous = first_of_month(month - timedelta(days=1))

        # What happened to each category in each month: [put in, spent, spent since budgeting started].
        by_category: dict[UUID, dict[date, list[Decimal]]] = {}
        # What each category spent on each day of this month and the one before.
        daily: dict[UUID, dict[date, Decimal]] = {}
        books = {a.id for a in accounts if a.parent_id is None and a.name in ("Expenses", "Income")}
        scaled, ignored = mixed_shares(postings, by_id, in_budget, books, currency.decimals)
        for index, p in enumerate(postings):
            # Spending is what a line says it was for, when its own account is not part of the budget.
            target = p.category_id if p.category_id in categories and p.account_id not in in_budget else None
            if target is not None and p.transaction_id in touching and index not in ignored:
                value = scaled.get(index, p.amount if p.side == PostingSide.DEBIT else -p.amount)
                figures = by_category.setdefault(target, {}).setdefault(first_of_month(p.date), [ZERO, ZERO, ZERO])
                figures[1] += value
                if start is not None and p.date >= start:
                    figures[2] += value
                if p.date >= previous:
                    days = daily.setdefault(target, {})
                    days[p.date] = days.get(p.date, ZERO) + value
        for day, category_id, amount in flows:
            if day <= through:
                by_category.setdefault(category_id, {}).setdefault(first_of_month(day), [ZERO, ZERO, ZERO])[0] += amount

        own: dict[UUID, tuple[Decimal, Decimal, Decimal]] = {
            category_id: self._carry(by_category.get(category_id, {}), month, category_id in envelopes)
            for category_id in categories
        }
        read = BudgetRead(
            assigned=sum((v[0] for v in own.values()), ZERO),
            activity=sum((v[1] for v in own.values()), ZERO),
            available=sum((v[2] for v in own.values()), ZERO),
            lines=self._lines(categories, own),
        )
        return read, own, daily

    @staticmethod
    def _carry(months: dict[date, list[Decimal]], month: date, envelope: bool) -> tuple[Decimal, Decimal, Decimal]:
        """A category's figures for `month`: (put in, spent, available at the month's end).

        What is in an envelope carries on: everything put in up to the month less everything spent, below zero when
        short (no reset on the 1st). Uncategorised is no envelope: nothing is available in it."""
        assigned, spent, _ = months.get(month, (ZERO, ZERO, ZERO))
        if not envelope:
            return assigned, spent, ZERO
        # Spending before the first fill left the accounts before budgeting began: it is in no envelope.
        left = sum((put - out for when, (put, _, out) in months.items() if when <= month), ZERO)
        return assigned, spent, left

    def _lines(
        self, categories: dict[UUID, BudgetCategory], own: dict[UUID, tuple[Decimal, Decimal, Decimal]]
    ) -> list[BudgetLine]:
        """One line per category, A to Z; a closed one only while something is left in it for the month."""
        zero = (ZERO, ZERO, ZERO)
        lines: list[BudgetLine] = []
        for category in sorted(categories.values(), key=lambda c: c.name.lower()):
            figures = own.get(category.id, zero)
            if category.closed_on is not None and not any(figures):
                continue
            a, s, v = figures
            lines.append(
                BudgetLine(
                    category_id=category.id,
                    name=category.name,
                    icon=category.icon,
                    tint=category.tint,
                    assigned=a,
                    activity=s,
                    available=v,
                )
            )
        return lines
