"""What needs the person's decision now: card bills that are due soon or overdue. Everything is worked out from the books on the spot; nothing is stored."""

from ..schemas.todo import TodoCard, TodoRead
from .account import AccountService


class TodoService:
    def __init__(self, accounts: AccountService):
        self.accounts = accounts

    def read(self) -> TodoRead:
        bills = [
            TodoCard(
                account_id=bill.account_id,
                path=path,
                bill=bill.bill,
                due_date=bill.due_date,
                days_to_due=bill.days_to_due,
            )
            for path, bill in self.accounts.bills_due()
        ]
        return TodoRead(card_bills=bills, count=len(bills))
