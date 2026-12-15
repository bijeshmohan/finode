"""Envelope budgeting on top of the ledger: assigned, activity, available and Ready to assign, moving and copying money. Only the plan is stored; the rest is derived (see docs/architecture/budget.md)."""

import calendar
from datetime import date, timedelta
from decimal import Decimal
from uuid import UUID

from ..clock import FIRST_DAY, LAST_DAY, local_today
from ..models.account import Account
from ..models.category import BudgetCategory
from ..models.transaction import PostingSide
from ..repositories import BudgetRepository, CategoryRepository, TransactionRepository
from ..schemas.budget import BudgetCard, BudgetLine, BudgetRead
from .account import AccountService
from .account_types import in_budget as budgeted
from .account_types import outside_type
from .transaction import decimal_places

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
    """Every unit of money gets a job (envelope budgeting) on top of the ledger.

    The only thing stored is the plan: how much of each month the user assigned to each spending category
    (`budget_categories`). Everything else is derived, so editing the ledger can never leave it stale:

    - *cash* is what the budget's accounts hold: every Cash and Credit account and every person's account
      (services/account_types.in_budget), debits minus credits, what is owed counting as negative.
    - *activity* of a category in a month is what was posted to it in transactions that touch a
      budget account: a bill a friend paid for you is spending on its day, as a card's would be.
    - *available* is everything assigned to the category up to the month minus its activity up to
      then, so what is left (or overspent) carries into the next month.
    - *ready to assign* is cash minus the sum of all categories' available money. Income arriving
      raises it; assigning, or spending beyond what was assigned, lowers it.

    The figures are in the user's currency and count entries up to the last day of the month.
    """

    def __init__(self, accounts: AccountService, tr: TransactionRepository, br: BudgetRepository):
        self.accounts = accounts
        self.tr = tr
        self.br = br
        self.cr = CategoryRepository(br.db, br.uid)

    # ---- reading ---------------------------------------------------------------------------------

    def _categories(self) -> dict[UUID, BudgetCategory]:
        """The spending categories (earning ones are not budgeted), closed ones too."""
        return {c.id: c for c in self.cr.list() if c.kind == "spending"}

    def _path(self, account: Account, by_id: dict[UUID, Account]) -> list[str]:
        names: list[str] = []
        seen: set[UUID] = set()
        current: Account | None = account
        while current is not None and current.parent_id is not None and current.id not in seen:
            seen.add(current.id)
            names.append(current.name)
            current = by_id.get(current.parent_id)
        return list(reversed(names))

    def spending_categories(self, include_closed: bool = False) -> list[BudgetCategory]:
        """The categories a payment can be given, A to Z."""
        found = [c for c in self._categories().values() if include_closed or c.closed_on is None]
        return sorted(found, key=lambda c: c.name.casefold())

    def view(self, month: date | None = None) -> BudgetRead:
        return self._compute(month)[0]

    def view_with_days(self, month: date | None = None) -> tuple[BudgetRead, dict[UUID, dict[date, Decimal]]]:
        """The month's budget and what each category spent on each day of the month and of the month before (Home's
        pace chart and its comparison with last month), from the same read of the books."""
        read, _, daily = self._compute(month)
        return read, daily

    def started(self) -> bool:
        """Whether an amount was ever assigned to a category, in any month."""
        return bool(self.br.list())

    def _compute(
        self, month: date | None
    ) -> tuple[BudgetRead, dict[UUID, tuple[Decimal, Decimal, Decimal, Decimal]], dict[UUID, dict[date, Decimal]]]:
        month = month_start(month)
        through = month_end(month)
        today = local_today()
        if month == first_of_month(today):
            through = min(through, today)  # what is dated later this month is not here yet: the budget is as of today
        currency = self.accounts.currency()
        accounts = self.accounts.ar.list()
        by_id = {a.id: a for a in accounts}
        categories = self._categories()

        in_budget: set[UUID] = set()
        budget_accounts: list[str] = []
        for a in accounts:
            if budgeted(a):
                in_budget.add(a.id)
                budget_accounts.append(":".join(self._path_with_root(a, by_id)))
        budget_accounts.sort()

        touching: set[UUID] = set()
        postings = self.tr.posting_rows(through)
        for p in postings:
            if p.account_id in in_budget:
                touching.add(p.transaction_id)

        every_row = self.br.list()
        allocations = [row for row in every_row if row.month <= month]
        # Money assigned to later months is out of what can be assigned now.
        later = sum((row.amount for row in every_row if row.month > month and row.category_id in categories), ZERO)
        previous = first_of_month(month - timedelta(days=1))
        assigned_here = {row.category_id for row in allocations if row.month == month}
        # Once anything is assigned this month the month is started, so there is nothing to offer a copy of.
        started = bool(assigned_here)
        copyable = sum(
            (
                row.amount
                for row in allocations
                if row.month == previous
                and row.category_id in categories
                and row.category_id not in assigned_here
                and categories[row.category_id].closed_on is None
            ),
            ZERO,
        )
        if started:
            copyable = ZERO
        # Budgeting starts with the first month anything was assigned: earlier spending already left the
        # accounts that cash is counted from, and must not show up as overspending.
        start = min((row.month for row in allocations), default=month)

        # The cards: Credit accounts (what you owe a person is in the budget too, but is not a card to pay).
        liabilities = {account_id for account_id in in_budget if by_id[account_id].type == "liabilities.cards"}
        # Per card: [balance (debits - credits) to the month's end, charged this month, paid this month].
        card_books: dict[UUID, list[Decimal]] = {account_id: [ZERO, ZERO, ZERO] for account_id in liabilities}

        cash = ZERO
        # What happened to each category in each month: [assigned, spent].
        by_category: dict[UUID, dict[date, list[Decimal]]] = {}
        # What each category spent on each day of this month and the one before.
        daily: dict[UUID, dict[date, Decimal]] = {}
        books = {a.id for a in accounts if a.parent_id is None and a.name in ("Expenses", "Income")}
        scaled, ignored = mixed_shares(postings, by_id, in_budget, books, currency.decimals)
        for index, p in enumerate(postings):
            if p.account_id in in_budget:
                cash += p.amount if p.side == PostingSide.DEBIT else -p.amount
                if p.account_id in liabilities:
                    book_ = card_books[p.account_id]
                    book_[0] += p.amount if p.side == PostingSide.DEBIT else -p.amount
                    if first_of_month(p.date) == month:
                        book_[2 if p.side == PostingSide.DEBIT else 1] += p.amount
            # Spending is what a line says it was for, when its own account is not part of the budget.
            target = p.category_id if p.category_id in categories and p.account_id not in in_budget else None
            if target is not None and p.transaction_id in touching and index not in ignored:
                if first_of_month(p.date) < start:
                    continue
                value = scaled.get(index, p.amount if p.side == PostingSide.DEBIT else -p.amount)
                figures = by_category.setdefault(target, {}).setdefault(first_of_month(p.date), [ZERO, ZERO])
                figures[1] += value
                if p.date >= previous:
                    days = daily.setdefault(target, {})
                    days[p.date] = days.get(p.date, ZERO) + value
        for row in allocations:
            if row.category_id in categories:
                by_category.setdefault(row.category_id, {}).setdefault(row.month, [ZERO, ZERO])[0] += row.amount

        own: dict[UUID, tuple[Decimal, Decimal, Decimal, Decimal]] = {
            category_id: self._roll(by_category.get(category_id, {}), month, previous) for category_id in categories
        }
        total_assigned = sum((v[0] for v in own.values()), ZERO)
        total_activity = sum((v[1] for v in own.values()), ZERO)
        total_available = sum((v[2] for v in own.values()), ZERO)
        total_overspent = sum((v[3] for v in own.values()), ZERO)
        cards = sorted(
            (
                BudgetCard(
                    account_id=account_id,
                    path=":".join(self._path_with_root(by_id[account_id], by_id)),
                    owed=max(ZERO, -balance),
                    charged=charged,
                    paid=paid,
                )
                for account_id, (balance, charged, paid) in card_books.items()
            ),
            key=lambda c: c.path,
        )
        reserved = sum((c.owed for c in cards), ZERO)

        lines = self._lines(categories, own)
        read = BudgetRead(
            month=month,
            currency=currency.code,
            ready_to_assign=cash - total_available - later,
            assigned_to_later_months=later,
            copyable=copyable,
            cash=cash,
            assigned=total_assigned,
            activity=total_activity,
            available=total_available,
            overspent_last_month=total_overspent,
            money_in_accounts=cash + reserved,
            reserved_for_cards=reserved,
            cards=cards,
            budget_accounts=budget_accounts,
            lines=lines,
        )
        return read, own, daily

    @staticmethod
    def _roll(
        months: dict[date, list[Decimal]], month: date, previous: date
    ) -> tuple[Decimal, Decimal, Decimal, Decimal]:
        """A category's figures for `month`: (assigned, spent, available, overspent last month).

        What is left carries into the next month, but an overspent category starts the next month at
        zero: the money it overspent has already left the budget's accounts, so it is taken out of
        what is ready to assign instead (cash overspending, as YNAB treats it). Within the month it
        happens in, the category just shows negative.
        """
        left = ZERO
        last: date | None = None
        for when in sorted(m for m in months if m < month):
            assigned, spent = months[when]
            left = max(ZERO, left) + assigned - spent
            last = when
        end_of_previous = left if last == previous else max(ZERO, left)
        assigned, spent = months.get(month, (ZERO, ZERO))
        return (
            assigned,
            spent,
            max(ZERO, end_of_previous) + assigned - spent,
            -end_of_previous if end_of_previous < 0 else ZERO,
        )

    def _path_with_root(self, account: Account, by_id: dict[UUID, Account]) -> list[str]:
        names = self._path(account, by_id)
        root = account
        while root.parent_id is not None and root.parent_id in by_id:
            root = by_id[root.parent_id]
        return [root.name, *names]

    def _lines(
        self, categories: dict[UUID, BudgetCategory], own: dict[UUID, tuple[Decimal, Decimal, Decimal, Decimal]]
    ) -> list[BudgetLine]:
        """One line per category, A to Z; a closed one only while something is left in it for the month."""
        zero = (ZERO, ZERO, ZERO, ZERO)
        lines: list[BudgetLine] = []
        for category in sorted(categories.values(), key=lambda c: c.name.lower()):
            figures = own.get(category.id, zero)
            if category.closed_on is not None and not any(figures):
                continue
            a, s, v, o = figures
            lines.append(
                BudgetLine(
                    category_id=category.id,
                    name=category.name,
                    icon=category.icon,
                    tint=category.tint,
                    assigned=a,
                    activity=s,
                    available=v,
                    overspent_last_month=o,
                )
            )
        return lines

    # ---- changing the plan -----------------------------------------------------------------------

    def _category(self, category_id: UUID) -> BudgetCategory:
        category = self._categories().get(category_id)
        if category is not None:
            return category
        found = self.cr.read(category_id)
        if found is None:
            raise BudgetError("category not found!")
        raise BudgetError(f"'{found.name}' is not a spending category: only spending categories can be budgeted!")

    def _check_amount(self, amount: Decimal) -> None:
        currency = self.accounts.currency()
        if decimal_places(amount) > currency.decimals:
            raise BudgetError(f"{currency.code} amounts can have at most {currency.decimals} decimal places!")

    def assigned(self, month: date, category_id: UUID) -> Decimal:
        row = self.br.read(month, category_id)
        return row.amount if row else ZERO

    def assign(self, month: date | None, category_id: UUID, amount: Decimal) -> BudgetRead:
        """Set what a category gets in a month (0 removes it)."""
        month = month_start(month)
        self._category(category_id)
        if amount < 0:
            # A month's amount may be negative to take back what an earlier month left in the category (that is what
            # Move money writes too), but never more than the category has left: past that it would show as overspent
            # with nothing spent and make Ready to assign larger than the money there is.
            available = self._compute(month)[1][category_id][2]
            taken = self.assigned(month, category_id) - amount
            if taken > available:
                name = self._category(category_id).name
                raise BudgetError(
                    f"only {max(available, ZERO):f} is available in '{name}' to take out: assign at least "
                    f"{self.assigned(month, category_id) - max(available, ZERO):f}!"
                )
        self._check_amount(amount)
        self.br.set(month, category_id, amount)
        self.br.db.commit()
        return self.view(month)

    def copy_previous(self, month: date | None) -> BudgetRead:
        """Assign this month what each category got last month, for the categories with nothing assigned yet."""
        month = month_start(month)
        previous = first_of_month(month - timedelta(days=1))
        categories = self._categories()
        rows = self.br.list(up_to=month)
        have = {row.category_id for row in rows if row.month == month}
        wanted = [
            row
            for row in rows
            if row.month == previous
            and row.category_id in categories
            and row.category_id not in have
            and categories[row.category_id].closed_on is None
        ]
        if not wanted:
            raise BudgetError(
                "last month has nothing assigned to copy!"
                if not any(row.month == previous for row in rows)
                else "everything last month had is already assigned this month!"
            )
        self.br.add_many((month, row.category_id, row.amount) for row in wanted)
        self.br.db.commit()
        return self.view(month)

    def move(self, month: date | None, from_id: UUID, to_id: UUID, amount: Decimal) -> BudgetRead:
        """Take money from one category's available and give it to another, in a month."""
        month = month_start(month)
        if from_id == to_id:
            raise BudgetError("choose two different categories!")
        source = self._category(from_id)
        self._category(to_id)  # must exist and be a category
        self._check_amount(amount)
        if amount <= 0:
            raise BudgetError("the amount must be positive!")
        available = self._compute(month)[1][from_id][2]
        if available <= 0:
            raise BudgetError(f"'{source.name}' has nothing available to move!")
        if amount > available:
            raise BudgetError(f"only {available:f} is available in '{source.name}'!")
        self.br.set(month, from_id, self.assigned(month, from_id) - amount)
        self.br.set(month, to_id, self.assigned(month, to_id) + amount)
        self.br.db.commit()
        return self.view(month)
