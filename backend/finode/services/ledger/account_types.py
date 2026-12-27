"""The kinds of account a person can add (`accounts.type`), in their starting order, and the two built-in groups that
cash flow retired in older books (see services/data/cash_flow.py).

The type decides the budget: Cash and Credit are inside it, Reserve and Loan outside (`BUDGET_KEYS`, `in_budget`).
An account never changes type, so no account ever moves across the budget's edge.

Each type is also a parent account, made by finode under the type's root (`accounts.system_key` = the type's key):
`Assets › Cash › HDFC`. A person's account of that type sits under it; the parent holds no entries of its own, and its
balance is the sum of the accounts under it.

A person has an account of each type too, named after them, under that type's own `Contacts` (`CONTACT_PARENTS`, the
parents' keys): `Assets › Cash › Contacts › Ravi` (what Ravi owes you, inside the budget), `Liabilities › Credit › Contacts
› Ravi` (what you owe Ravi), and the same under Reserve and Loan for a large, longer loan kept outside the budget. They
are accounts of their type in every way (the owner's choice, 2026-12-22): the budget follows from the type and they count
in its total. `accounts.contact_id` says whose they are; finode makes them with the contact."""

from typing import Protocol

from ...category_icons import CARD, CASH
from ...models.account import BUDGET_KEYS

TYPE_KEYS: tuple[str, ...] = ("assets.cash", "liabilities.cards", "assets.investment", "liabilities.loan")
TYPE_NAMES: dict[str, str] = {
    "assets.cash": "Cash",
    "liabilities.cards": "Credit",
    "assets.investment": "Reserve",
    "liabilities.loan": "Loan",
}
# The parent that holds contacts' accounts under each type (`accounts.system_key`), by the type's key.
CONTACTS_NAME = "Contacts"
CONTACT_PARENTS: dict[str, str] = {key: f"{key}.contacts" for key in TYPE_KEYS}
CONTACT_PARENT_KEYS: frozenset[str] = frozenset(CONTACT_PARENTS.values())
# Each type's icon (drawn from the app's category-icons.json; tests/guards/test_category_icon_set.py checks it is there).
TYPE_ICONS: dict[str, str] = {
    "assets.cash": CASH,
    "liabilities.cards": CARD,
    "assets.investment": "trending-up",
    "liabilities.loan": "landmark",
}
# The root each type sits under: what an account of that type holds (Assets) or owes (Liabilities).
TYPE_ROOTS: dict[str, str] = {
    "assets.cash": "Assets",
    "liabilities.cards": "Liabilities",
    "assets.investment": "Assets",
    "liabilities.loan": "Liabilities",
}
# The types of 2026-11-22 to 2026-12-02 that folded into Cash (a bank account, cash, a prepaid wallet): an older file,
# import label or saved order that names one means Cash.
LEGACY_KEYS: dict[str, str] = {"assets.bank": "assets.cash", "assets.wallet": "assets.cash"}
# The built-in Investments and Loans groups of older books (version 6 or older): their accounts are converted into
# categories and the groups go. Not the Reserve and Loan types of today, whose keys differ.
RETIRED_KEYS: tuple[str, ...] = ("assets.investments", "liabilities.loans")


def current_key(key: str | None) -> str | None:
    """A type key as it is now: an older one (Bank Account, Prepaid Wallet) is Cash; anything else unchanged."""
    return LEGACY_KEYS.get(key, key) if key is not None else None


class _Typed(Protocol):
    @property
    def type(self) -> str | None: ...


def type_key(account: _Typed) -> str | None:
    """The account's type (`TYPE_KEYS`), or None for anything else: a root, a type's parent, a category, Opening
    Balances."""
    return account.type if account.type in TYPE_KEYS else None


def type_icon(account: _Typed) -> str | None:
    """The icon of the account's type, or None when it has none (a root, a category, Opening Balances)."""
    key = type_key(account)
    return TYPE_ICONS[key] if key else None


def in_budget(account: _Typed) -> bool:
    """Whether the account's money is part of the budget: a Cash or Credit account is (a person's included), a Reserve or
    Loan is not (nor a type's own parent, a root or Opening Balances)."""
    return account.type in BUDGET_KEYS


def outside_type(account: _Typed) -> bool:
    """A Reserve or a Loan (a person's included): an account outside the budget."""
    return account.type in TYPE_KEYS and account.type not in BUDGET_KEYS


def type_order(saved: str | None) -> list[str]:
    """The person's order of the types from what the profile keeps (older keys read as Cash, each type once, unknown
    ones dropped); a type the saved order leaves out (one added since) comes after the rest, in the starting order."""
    keys: list[str] = []
    for k in (saved or "").split(","):
        key = current_key(k) if k else None
        if key in TYPE_KEYS and key not in keys:
            keys.append(key)
    return keys + [key for key in TYPE_KEYS if key not in keys]
