"""What needs the person's decision now: card bills that are due soon or overdue, and the bill that comes next. Everything
is worked out from the books on the spot; nothing is stored."""

from ...schemas.account import CardBill
from ...schemas.todo import TodoCard, TodoRead
from ..ledger import cards
from ..ledger.account import AccountService


def _card(path: str, bill: CardBill) -> TodoCard:
    return TodoCard(
        account_id=bill.account_id,
        path=path,
        bill=bill.bill,
        due_date=bill.due_date,
        days_to_due=bill.days_to_due,
    )


class TodoService:
    def __init__(self, accounts: AccountService):
        self.accounts = accounts

    def read(self) -> TodoRead:
        bills = [_card(path, bill) for path, bill in self.accounts.bills_to_pay()]
        due = [b for b in bills if b.days_to_due <= cards.DUE_SOON_DAYS]
        # The soonest first, so the next one is the first that is not due yet.
        return TodoRead(card_bills=due, count=len(due), next_bill=next(iter(bills[len(due) :]), None))
