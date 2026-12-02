"""The kinds of account a person can add (`accounts.type`), in their starting order, and the two built-in groups that
cash flow retired in older books (see services/cash_flow.py).

Each type is also a parent account, made by finode under the type's root (`accounts.system_key` = the type's key):
`Assets › Cash › HDFC`. A person's account of that type sits under it; the parent holds no entries of its own, and its
balance is the sum of the accounts under it."""

from typing import Protocol

from ..category_icons import CARD, CASH

TYPE_KEYS: tuple[str, ...] = ("assets.cash", "liabilities.cards")
TYPE_NAMES: dict[str, str] = {
    "assets.cash": "Cash",
    "liabilities.cards": "Credit",
}
# Each type's icon (drawn from the app's category-icons.json; tests/guards/test_category_icon_set.py checks it is there).
TYPE_ICONS: dict[str, str] = {
    "assets.cash": CASH,
    "liabilities.cards": CARD,
}
# The root each type sits under: what an account of that type holds (Assets) or owes (Liabilities).
TYPE_ROOTS: dict[str, str] = {
    "assets.cash": "Assets",
    "liabilities.cards": "Liabilities",
}
# The types of 2026-11-22 to 2026-12-02 that folded into Cash (a bank account, cash, a prepaid wallet): an older file,
# import label or saved order that names one means Cash.
LEGACY_KEYS: dict[str, str] = {"assets.bank": "assets.cash", "assets.wallet": "assets.cash"}
# Investments and Loans: their accounts are converted into categories and the groups go.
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
    """Whether the account's money is part of the budget: every account of a type is (a type's own parent has no
    type: it holds no money of its own)."""
    return type_key(account) is not None


def type_order(saved: str | None) -> list[str]:
    """The person's order of the types from what the profile keeps (older keys read as Cash, each type once); the
    starting order when it says otherwise."""
    keys: list[str] = []
    for k in (saved or "").split(","):
        key = current_key(k) if k else None
        if key is not None and key not in keys:
            keys.append(key)
    return keys if sorted(keys) == sorted(TYPE_KEYS) else list(TYPE_KEYS)
