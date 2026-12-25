"""What the to-do bell lists: card bills due."""

from datetime import date as Date
from decimal import Decimal
from uuid import UUID

from pydantic import BaseModel


class TodoCard(BaseModel):
    """A card's (or loan's) bill that is due within a few days or overdue, and still not paid."""

    account_id: UUID
    # The account's path, e.g. Liabilities:Credit:Visa.
    path: str
    bill: Decimal
    due_date: Date
    # Negative once overdue: -2 is two days overdue.
    days_to_due: int


class TodoRead(BaseModel):
    """What needs a decision now. Nothing is stored: each item is a fact about the books and goes when it is fixed."""

    # Bills due within a few days or overdue (one each).
    card_bills: list[TodoCard] = []
    # The next bill after those: what comes next when nothing needs a decision.
    next_bill: TodoCard | None = None
    count: int = 0
