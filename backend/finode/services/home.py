"""Home's numbers, for the finode app: a month's budget at a glance with its pace against last month, what leaves the
accounts in the next seven days, where the money went and which categories are worth a look, one comparison with last
month, net worth, the month's first entries, and a new person's first steps. Nothing is stored: every figure is worked
out from the books when Home is read, by plain rules (no model is asked)."""

import calendar
from dataclasses import dataclass, field
from datetime import date, timedelta
from decimal import ROUND_DOWN, Decimal
from typing import Literal
from uuid import UUID

from ..clock import local_today, month_progress
from ..schemas.account import AccountRead
from ..schemas.budget import BudgetLine
from ..schemas.report import SummaryRead
from .account import AccountService
from .account_types import type_key
from .budget import BudgetService
from .category import CategoryService
from .coming_up import ComingUpService
from .coming_up_view import coming_days
from .net_worth import net_worth
from .report import ReportService
from .transaction import TransactionService
from .transaction_rows import HOME_FIRST, AccountIndex, LinePart, RowKind, TransactionRow, list_rows, to_row

RECENT_LIMIT = 8
StepKey = Literal["account", "spend", "budget"]
ZERO = Decimal(0)
MONEY_ZERO = Decimal("0.00")  # a sum of money that may be empty, written as the budget writes its figures
SOON_DAYS = 7  # Next 7 days: what leaves (or reaches) the accounts from tomorrow to a week from today
WHERE_PARTS = 5  # Where it went: the biggest categories, the rest as "Other"
# The colours of its pieces, in order: an envelope has none of its own. The rest is slate.
WHERE_TINTS = ("blue", "amber", "violet", "cyan", "rose")
WATCH_MOST = 3  # Worth a look: at most this many categories, the most overspent first
NEARLY_OUT = Decimal("0.1")  # an envelope is nearly out with a tenth or less of what it had left
INSIGHT_SHARE = Decimal("0.2")  # an envelope's change from last month is worth saying at a fifth of its size
CHART_SCALE = 1000  # the pace chart's points: thousandths of the chart's height


@dataclass
class Glance:
    has_budget: bool  # spending with no plan at all is not "over budget"
    left: Decimal
    spent: Decimal
    assigned: Decimal
    carried: Decimal  # what earlier months left in the categories
    of: Decimal  # what there was to spend
    percent: int
    pace: int | None  # how far through the month today is: the tick on the bar (none for a past month)


@dataclass
class Step:
    key: StepKey
    title: str
    done: bool
    hint: str | None = None


@dataclass
class Pace:
    """The pace chart: what was spent by the end of each day, in thousandths of the chart's height (the app draws them,
    the money stays on the server), for the month and for the month before, and where the budget's line sits."""

    this_month: list[int]  # day 1 to today (a past month: to its last day)
    last_month: list[int]  # every day of the month before
    budget: int | None  # what there was to spend; none without a budget
    last_month_name: str  # "November"
    # What the month before had spent by the same day, and the difference (negative: less this month).
    last_by_now: Decimal
    versus_last: Decimal


@dataclass
class SoonRow:
    """One row of Next 7 days: an entry dated ahead or a card's bill to pay."""

    date: date
    title: str
    amount: Decimal
    kind: RowKind
    icon: str
    tint: str | None = None
    line: list[LinePart] = field(default_factory=list)
    bill: bool = False  # a card's bill: "Due Wed 16 Dec"
    account_id: UUID | None = None  # the card, for Pay bill


@dataclass
class Soon:
    rows: list[SoonRow]
    going_out: Decimal  # what leaves the Cash accounts (bank, cash, wallets)
    cash_after: Decimal  # what they will still hold afterwards


@dataclass
class Share:
    """One part of Where it went: an envelope (or the rest, as Other, with no id)."""

    envelope_id: UUID | None
    name: str
    tint: str  # the colour of its piece, by its place in the list
    amount: Decimal
    part: int = 0  # its share of the month's spending, in thousandths (the width of its piece of the bar)


@dataclass
class Watch:
    """An envelope worth a look: short (`left` below zero) or nearly out."""

    envelope_id: UUID
    name: str
    spent: Decimal
    of: Decimal
    left: Decimal


@dataclass
class Insight:
    """One comparison with last month: what an envelope spent by today against what it had by the same day then."""

    envelope_id: UUID
    name: str
    difference: Decimal  # always positive
    less: bool
    last_month_name: str


@dataclass
class Worth:
    total: Decimal
    change: Decimal  # since the end of last month


@dataclass
class Home:
    when: date
    is_current: bool
    summary: SummaryRead
    has_recorded: bool
    glance: Glance
    steps: list[Step]  # all of them; the page shows them only while some are left
    rows: list[TransactionRow]
    total: int  # the month's entries in all (the rows are the first few)
    roots: dict[str, UUID]
    days_left: int = 0  # today included; none for a past month
    per_day: Decimal | None = None  # what is left, spread over the days left (whole units, rounded down)
    pace: Pace | None = None
    soon: Soon | None = None
    where: list[Share] = field(default_factory=list)
    watch: list[Watch] = field(default_factory=list)
    insight: Insight | None = None
    worth: Worth | None = None

    @property
    def steps_left(self) -> bool:
        return not all(step.done for step in self.steps)


def greeting(hour: int, first_name: str | None) -> str:
    """What Home says in the top bar (the owner's choice, 2026-12-01): the time of day, by finode's clock, and the
    person's first name when they gave one ("Good morning, Bijesh")."""
    part = "morning" if 5 <= hour < 12 else "afternoon" if 12 <= hour < 17 else "evening"
    name = (first_name or "").strip()
    return f"Good {part}, {name}" if name else f"Good {part}"


def home_view(
    when: date,
    accounts: AccountService,
    categories: CategoryService,
    reports: ReportService,
    transactions: TransactionService,
    budget: BudgetService,
    coming: ComingUpService | None = None,
) -> Home:
    """Home for the month beginning `when` (never one that has not started). `coming` adds Next 7 days."""
    this_month = local_today().replace(day=1)
    when = min(when, this_month)
    is_current = when == this_month
    month_end = when.replace(day=calendar.monthrange(when.year, when.month)[1])
    summary = reports.summary() if is_current else reports.summary(when, month_end)
    all_accounts = accounts.list()
    index = AccountIndex.build(all_accounts, categories.list(include_closed=True))
    # The chosen month's own entries, newest first (this month up to today), a few at first and "Show more" for the rest.
    chunk, total = transactions.page(0, HOME_FIRST, date_from=when, date_to=min(month_end, local_today()))
    recent = list_rows(chunk, index, transactions)
    roots = {a.name: a.id for a in all_accounts if a.parent_id is None}
    system_ids = {a.id for a in all_accounts if AccountService.is_opening_balances(a, all_accounts)}
    has_account = any(type_key(a) and not a.contact_account for a in all_accounts)

    # Opening balances are bookkeeping, not a transaction the person recorded.
    def recorded(rows: list[TransactionRow]) -> bool:
        return any(not any(p.account_id in system_ids for p in row.transaction.postings) for row in rows)

    has_recorded = recorded(recent)
    if (
        not has_recorded
    ):  # a month with nothing yet: look at the latest entries of any month (dated ahead is not recent)
        has_recorded = recorded(
            [to_row(t, index) for t in transactions.list(date_to=local_today(), limit=RECENT_LIMIT)]
        )
    steps = [
        Step("account", "Add a bank account, cash or card", has_account),
        Step("spend", "Record your first spend", has_recorded, "Takes about ten seconds"),
        Step("budget", "Fill your envelopes", budget.started(), "Set aside rent and food"),
    ]
    plan, daily = budget.view_with_days(when)
    # Left in envelopes (the owner's choice, 2026-12-19): what is in them at the month's end, a short envelope counting
    # nothing (it shows under Watch instead), out of that and what was spent this month.
    left = sum((line.available for line in plan.lines if line.available > 0), MONEY_ZERO)
    to_spend = plan.activity + left
    glance = Glance(
        has_budget=budget.started(),
        left=left,
        spent=plan.activity,
        assigned=plan.assigned,
        carried=plan.available - plan.assigned + plan.activity,
        of=to_spend,
        percent=int(min(max(plan.activity / to_spend, Decimal(0)), Decimal(1)) * 100) if to_spend > 0 else 0,
        pace=month_progress() if is_current else None,
    )
    home = Home(when, is_current, summary, has_recorded, glance, steps, recent, total, dict(roots))
    today = local_today()
    home.pace = _pace(
        when, month_end, today if is_current else month_end, daily, to_spend if glance.has_budget else None
    )
    home.where = _where(plan.lines, plan.unfiled)
    home.watch = _watch(plan.lines) if glance.has_budget else []
    if is_current:
        home.days_left = month_end.day - today.day + 1
        if glance.has_budget and left > 0:
            home.per_day = (left / home.days_left).quantize(Decimal(1), rounding=ROUND_DOWN)
        home.insight = _insight(when, today, daily, plan.lines, {w.envelope_id for w in home.watch})
        if coming is not None:
            home.soon = _soon(today, coming, accounts, categories, all_accounts)
        if has_account:
            now = net_worth(all_accounts).total
            before = net_worth(accounts.list(as_of=when - timedelta(days=1))).total
            home.worth = Worth(now, now - before)
    return home


def _month_name(day: date) -> str:
    return calendar.month_name[day.month]


def _pace(
    when: date, last_day: date, through: date, daily: dict[UUID, dict[date, Decimal]], budget: Decimal | None
) -> Pace:
    """What was spent by the end of each day of the month (to `through`) and of the month before, as points of a chart
    tall enough for both and for the budget's line."""
    by_day: dict[date, Decimal] = {}
    for days in daily.values():
        for day, amount in days.items():
            by_day[day] = by_day.get(day, ZERO) + amount
    before = (when - timedelta(days=1)).replace(day=1)
    before_days = calendar.monthrange(before.year, before.month)[1]

    def running(first: date, count: int) -> list[Decimal]:
        found: list[Decimal] = []
        total = ZERO
        for n in range(count):
            total += by_day.get(first + timedelta(days=n), ZERO)
            found.append(total)
        return found

    this = running(when, (min(through, last_day) - when).days + 1)
    last = running(before, before_days)
    top = max([*this, *last, budget or ZERO, ZERO])
    top = top * Decimal("1.08") if top > 0 else Decimal(1)

    def point(amount: Decimal) -> int:
        return int((max(amount, ZERO) / top * CHART_SCALE).to_integral_value())

    last_by_now = last[min(len(this), before_days) - 1] if last else ZERO
    spent = this[-1] if this else ZERO
    return Pace(
        this_month=[point(a) for a in this],
        last_month=[point(a) for a in last],
        budget=point(budget) if budget is not None and budget > 0 else None,
        last_month_name=_month_name(before),
        last_by_now=last_by_now,
        versus_last=spent - last_by_now,
    )


def _where(lines: list[BudgetLine], unfiled: Decimal = ZERO) -> list[Share]:
    """The month's spending by envelope, biggest first; past the first few, the rest together as Other, and last what
    left the budget in no envelope yet (it waits to be filed)."""
    spent = sorted((line for line in lines if line.activity > 0), key=lambda line: (-line.activity, line.name.lower()))
    shares = [
        Share(line.envelope_id, line.name, tint, line.activity)
        for line, tint in zip(spent[:WHERE_PARTS], WHERE_TINTS, strict=False)
    ]
    rest = sum((line.activity for line in spent[WHERE_PARTS:]), ZERO)
    if rest > 0:
        shares.append(Share(None, "Other", "slate", rest))
    if unfiled > 0:
        shares.append(Share(None, "In no envelope", "slate", unfiled))
    whole = sum((share.amount for share in shares), ZERO)
    for share in shares:
        share.part = int((share.amount / whole * CHART_SCALE).to_integral_value())
    return shares


def _watch(lines: list[BudgetLine]) -> list[Watch]:
    """The categories worth a look this month: overspent ones (most over first), then those with a tenth or less of
    what they had left, the closest to empty first."""

    def watch(line: BudgetLine) -> Watch:
        return Watch(
            line.envelope_id,
            line.name,
            line.activity,
            line.activity + max(line.available, ZERO),
            line.available,
        )

    over = sorted((line for line in lines if line.available < 0), key=lambda line: line.available)
    nearly = sorted(
        (
            line
            for line in lines
            if line.available > 0
            and line.activity > 0
            and line.available <= NEARLY_OUT * (line.activity + line.available)
        ),
        key=lambda line: line.available / (line.activity + line.available),
    )
    return [watch(line) for line in [*over, *nearly][:WATCH_MOST]]


def _insight(
    when: date, today: date, daily: dict[UUID, dict[date, Decimal]], lines: list[BudgetLine], skip: set[UUID]
) -> Insight | None:
    """The envelope whose spending so far differs most from what it had spent by the same day last month, when the
    difference is at least a fifth of the larger of the two (an envelope already worth a look is left out)."""
    before = (when - timedelta(days=1)).replace(day=1)
    same_day = before.replace(day=min(today.day, calendar.monthrange(before.year, before.month)[1]))
    best: tuple[Decimal, BudgetLine, Decimal] | None = None
    for line in lines:
        if line.envelope_id in skip:
            continue
        days = daily.get(line.envelope_id, {})
        now = sum((a for d, a in days.items() if when <= d <= today), ZERO)
        then = sum((a for d, a in days.items() if before <= d <= same_day), ZERO)
        difference = now - then
        if difference == 0 or abs(difference) < INSIGHT_SHARE * max(now, then):
            continue
        if best is None or abs(difference) > abs(best[0]):
            best = (difference, line, then)
    if best is None:
        return None
    difference, line, _ = best
    return Insight(line.envelope_id, line.name, abs(difference), difference < 0, _month_name(before))


def _soon(
    today: date,
    coming: ComingUpService,
    accounts: AccountService,
    categories: CategoryService,
    all_accounts: list[AccountRead],
) -> Soon:
    """What leaves or reaches the accounts from tomorrow to a week from today (entries
    dated ahead), and card bills due by then or overdue, with what the Cash accounts will hold after."""
    # Money to pay with: what a person owes you counts in the Cash total but cannot pay a bill, so it is left out here.
    cash_ids = {a.id for a in all_accounts if a.type == "assets.cash" and not a.contact_account}
    cash_now = sum((a.balance for a in all_accounts if a.id in cash_ids), ZERO)
    found = coming_days(coming, accounts, categories, today + timedelta(days=SOON_DAYS))
    rows: list[SoonRow] = []
    change = ZERO
    for day in found.days:
        for r in day.rows:
            rows.append(SoonRow(day.date, r.title, r.item.amount, r.kind, r.icon, r.tint, r.line))
            change += sum((line.amount for line in r.item.debits if line.account_id in cash_ids), ZERO)
            change -= sum((line.amount for line in r.item.credits if line.account_id in cash_ids), ZERO)
    names = {a.id: a.name for a in all_accounts}
    for _, bill in accounts.bills_due(today):
        if bill.due_date <= today + timedelta(days=SOON_DAYS):
            name = names.get(bill.account_id, "Card")
            rows.append(
                SoonRow(
                    bill.due_date,
                    f"{name} bill",
                    bill.bill,
                    "transfer",
                    "credit-card",
                    "slate",
                    bill=True,
                    account_id=bill.account_id,
                )
            )
            change -= bill.bill
    rows.sort(key=lambda r: (r.date, r.title.casefold()))
    return Soon(rows, max(-change, ZERO), cash_now + change)
