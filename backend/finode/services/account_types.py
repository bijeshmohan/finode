"""The kinds of account a person can add (`accounts.type`), in their starting order, and the two built-in groups that
cash flow retired in older books (see services/cash_flow.py).

The type decides the budget: Cash and Credit are inside it, Investment and Loan outside (`BUDGET_KEYS`, `in_budget`).
An account never changes type, so no account ever moves across the budget's edge.

Each type is also a parent account, made by finode under the type's root (`accounts.system_key` = the type's key):
`Assets › Cash › HDFC`. A person's account of that type sits under it; the parent holds no entries of its own, and its
balance is the sum of the accounts under it.

A person's two accounts (Ravi owes you, you owe Ravi) sit under a parent of their own, `Contacts`, one under Assets and
one under Liabilities (`CONTACT_KEYS`, carried as the accounts' type and the parents' key). Contacts is not a type a
person picks: finode makes those accounts with the contact. They are inside the budget, like Credit."""

from typing import Protocol

from ..category_icons import CARD, CASH

TYPE_KEYS: tuple[str, ...] = ("assets.cash", "liabilities.cards", "assets.investment", "liabilities.loan")
TYPE_NAMES: dict[str, str] = {
    "assets.cash": "Cash",
    "liabilities.cards": "Credit",
    "assets.investment": "Investment",
    "liabilities.loan": "Loan",
}
# A person's accounts: what they owe you (under Assets › Contacts) and what you owe them (under Liabilities › Contacts).
CONTACT_KEYS: tuple[str, ...] = ("assets.contacts", "liabilities.contacts")
CONTACTS_NAME = "Contacts"
CONTACT_ROOTS: dict[str, str] = {"assets.contacts": "Assets", "liabilities.contacts": "Liabilities"}
# The types whose money is budgeted; the others are recorded and count towards what a person owns, never the budget.
# A person's accounts are budgeted too: what a friend paid for you is spending on the day, settling up a transfer.
BUDGET_KEYS: frozenset[str] = frozenset({"assets.cash", "liabilities.cards", *CONTACT_KEYS})
# The money a person holds or owes on their own accounts (cash on hand), people's accounts left out.
MONEY_KEYS: frozenset[str] = frozenset({"assets.cash", "liabilities.cards"})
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
# categories and the groups go. Not the Investment and Loan types of today, whose keys differ.
RETIRED_KEYS: tuple[str, ...] = ("assets.investments", "liabilities.loans")


def current_key(key: str | None) -> str | None:
    """A type key as it is now: an older one (Bank Account, Prepaid Wallet) is Cash; anything else unchanged."""
    return LEGACY_KEYS.get(key, key) if key is not None else None


class _Typed(Protocol):
    @property
    def type(self) -> str | None: ...


def type_key(account: _Typed) -> str | None:
    """The account's type (`TYPE_KEYS`), or None for anything else: a root, a type's parent, Opening Balances, a
    person's account."""
    return account.type if account.type in TYPE_KEYS else None


def type_icon(account: _Typed) -> str | None:
    """The icon of the account's type, or None when it has none (a root, Opening Balances, a person's account)."""
    key = type_key(account)
    return TYPE_ICONS[key] if key else None


def in_budget(account: _Typed) -> bool:
    """Whether the account's money is part of the budget: a Cash or Credit account and a person's account are, an
    Investment or Loan is not (nor a type's own parent, a root or Opening Balances)."""
    return account.type in BUDGET_KEYS


def contact_type(account: _Typed) -> bool:
    """A person's account (Assets › Contacts › Ravi, Liabilities › Contacts › Ravi)."""
    return account.type in CONTACT_KEYS


def outside_type(account: _Typed) -> bool:
    """An Investment or a Loan: an account of a type that is outside the budget, so money crossing to or from it
    carries a category."""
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
