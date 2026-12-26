"""What is coming up for the budget: entries dated after today, up to a day. Nothing is stored: the list is always what the
books say now."""

from collections.abc import Iterable
from datetime import date, timedelta
from decimal import Decimal

from ...clock import local_today
from ...models.transaction import PostingSide
from ...schemas.coming_up import ComingUpItem, ComingUpLine, ComingUpRead
from ...schemas.transaction import PostingBase
from ..ledger.account import AccountService
from ..ledger.account_types import in_budget as budgeted
from ..ledger.transaction import TransactionService
from .budget import BudgetError, month_end

MAX_ENTRIES = 200
MAX_DAYS_AHEAD = 366


class ComingUpService:
    def __init__(self, accounts: AccountService, transactions: TransactionService):
        self.accounts = accounts
        self.transactions = transactions

    def view(self, through: date | None = None) -> ComingUpRead:
        today = local_today()
        through = through or month_end(today)
        if through > today + timedelta(days=MAX_DAYS_AHEAD):
            raise BudgetError(f"look at most {MAX_DAYS_AHEAD} days ahead!")
        accounts = self.accounts.ar.list()
        by_id = {a.id: a for a in accounts}
        in_budget = {a.id for a in accounts if budgeted(a)}
        roots = {a.id: AccountService.root_name(a, by_id) for a in accounts}
        items: list[ComingUpItem] = []

        def lines(postings: Iterable[PostingBase], side: PostingSide) -> list[ComingUpLine]:
            return [
                ComingUpLine(account_id=p.account_id, category_id=p.category_id, amount=p.amount)
                for p in postings
                if p.side == side and p.account_id is not None
            ]

        if through > today:
            for t in self.transactions.list(None, today + timedelta(days=1), through, MAX_ENTRIES, 0):
                debits, credits = lines(t.postings, PostingSide.DEBIT), lines(t.postings, PostingSide.CREDIT)
                if not any(line.account_id in in_budget for line in debits + credits):
                    continue  # nothing here touches the budget's accounts
                items.append(
                    ComingUpItem(
                        date=t.date,
                        payee=t.payee,
                        amount=sum((line.amount for line in debits), Decimal(0)),
                        income=any(roots.get(line.account_id) == "Income" for line in credits),
                        transaction_id=t.id,
                        debits=debits,
                        credits=credits,
                    )
                )
        items.sort(key=lambda i: (i.date, (i.payee or "").casefold()))
        directions = {i.income for i in items}
        total = sum((i.amount for i in items), Decimal(0)) if len(directions) == 1 else None
        return ComingUpRead(through=through, count=len(items), total=total, items=items)
