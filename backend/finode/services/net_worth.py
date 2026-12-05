"""Net worth: everything a person owns less everything they owe, inside the budget or not, counted at what was paid
(no market value). It is read from the parents finode makes, so every account counts once: Cash, Investment and what
people owe you on one side, Credit, Loan and what you owe people on the other. Nothing is stored."""

from dataclasses import dataclass
from decimal import Decimal

from ..schemas.account import AccountRead
from .account_types import CONTACT_KEYS, TYPE_KEYS, TYPE_NAMES

ZERO = Decimal("0.00")
# The order the sum is shown in: what you own, then what you owe.
ORDER: tuple[str, ...] = (
    "assets.cash",
    "assets.investment",
    "assets.contacts",
    "liabilities.cards",
    "liabilities.loan",
    "liabilities.contacts",
)
NAMES: dict[str, str] = {**TYPE_NAMES, "assets.contacts": "People owe you", "liabilities.contacts": "You owe people"}


@dataclass
class NetWorthLine:
    key: str
    name: str
    # What the accounts under it hold (or, for a liability, owe): a liability's amount is taken off.
    amount: Decimal
    owed: bool


@dataclass
class NetWorth:
    total: Decimal
    assets: Decimal
    liabilities: Decimal
    lines: list[NetWorthLine]


def net_worth(accounts: list[AccountRead]) -> NetWorth:
    """The figure and its sum, from the person's accounts as `AccountService.list` reads them (balances to its day)."""
    parents: dict[str, Decimal] = {
        str(a.system_key): a.balance for a in accounts if a.system_key in (*TYPE_KEYS, *CONTACT_KEYS)
    }
    lines = [NetWorthLine(key, NAMES[key], parents.get(key, ZERO), key.startswith("liabilities.")) for key in ORDER]
    assets = sum((line.amount for line in lines if not line.owed), ZERO)
    liabilities = sum((line.amount for line in lines if line.owed), ZERO)
    return NetWorth(assets - liabilities, assets, liabilities, lines)
