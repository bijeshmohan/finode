"""The accounts the Add screen offers in one tap, before the whole list: the ones the person usually picks there. Nothing
is chosen for them (see docs/developer/reference/ui-pages.md, "The usual accounts"). The phones work out the same on
their own books (data/books/FormPages)."""

from collections.abc import Mapping
from datetime import date, timedelta
from uuid import UUID

from ...schemas.views import UsualAccounts
from ..ledger.account_types import TYPE_NAMES
from ..ledger.transaction import TransactionService
from ..pages.pickers import PickGroups, PickOption

USUAL_DAYS = 90  # how far back what is usual is looked for
USUAL_ACCOUNTS = 4  # one more than the app shows: a transfer's other side may already have one of them


def ranked(offered: list[PickOption], uses: Mapping[UUID, tuple[int, date]]) -> list[UUID]:
    """The accounts used most first (of two, the one used last), then those of the budget not used lately, in the
    picker's order."""
    used = [o for o in offered if o.id in uses]
    used.sort(key=lambda o: uses[o.id], reverse=True)
    rest = [o for o in offered if o.id not in uses and o.budget]
    return [o.id for o in used + rest][:USUAL_ACCOUNTS]


def usual_accounts(transactions: TransactionService, groups: PickGroups, today: date) -> UsualAccounts:
    """`groups` is what the pickers offer a new entry (services/pages/pickers.posting_groups)."""
    offered = [o for title, options in groups if title in TYPE_NAMES.values() for o in options]
    uses = transactions.account_uses(today - timedelta(days=USUAL_DAYS), today)
    return UsualAccounts(
        expense=ranked(offered, uses.get("expense", {})),
        income=ranked(offered, uses.get("income", {})),
        transfer_from=ranked(offered, uses.get("transfer_from", {})),
        transfer_to=ranked(offered, uses.get("transfer_to", {})),
    )
