"""Which line of a plain money-moves-from-here-to-there entry a category goes on."""

from uuid import UUID

from ...models.account import Account
from ...schemas.transaction import PostingCreate
from .account_types import in_budget


def label_simple(accounts: dict[UUID, Account], postings: list[PostingCreate], category: UUID) -> None:
    """Put a category on a simple entry: on the side that is not in the budget and does not stand for a category itself
    (the loan or fund being paid), the one place a label says anything. If there is none, it goes on the first line
    and the entry's checks name the problem."""
    for posting in postings:
        account = accounts.get(posting.target)
        if account is not None and not in_budget(account):
            posting.category_id = category
            return
    postings[0].category_id = category
