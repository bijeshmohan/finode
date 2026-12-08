"""The accounts as a tree under the five roots, in the order the app shows them: shared by every list of accounts."""

from __future__ import annotations

from dataclasses import dataclass, field
from uuid import UUID

from ..schemas import AccountRead
from .account import AccountService
from .account_types import CONTACT_KEYS, OUTSIDE_NAME, TYPE_KEYS

ROOT_ORDER = ("Assets", "Liabilities", "Equity", "Income", "Expenses")


@dataclass
class Node:
    account: AccountRead
    depth: int = 0
    kind: str = "user"  # root | type (a type's own parent) | system | user
    path: str = ""
    postable: bool = False
    children: list[Node] = field(default_factory=list)
    # For the accounts page: whether the account is closed (closed ones wait behind "Load more").
    closed: bool = False

    @property
    def is_leaf(self) -> bool:
        return not self.children

    @property
    def is_group(self) -> bool:
        """A root or a type's parent: a shelf of accounts (a person's account holds none)."""
        return self.kind == "type" or bool(self.children)

    def walk(self):
        yield self
        for child in self.children:
            yield from child.walk()


def build_tree(accounts: list[AccountRead], order: list[str] | None = None) -> list[Node]:
    """The accounts under their roots (root › type › account under Assets and Liabilities), the types in the person's
    `order`, accounts by name."""
    nodes = {a.id: Node(a) for a in accounts}
    roots: list[Node] = []
    for node in nodes.values():
        parent = nodes.get(node.account.parent_id) if node.account.parent_id else None
        if parent is None:
            node.kind = "root"
            roots.append(node)
        else:
            parent.children.append(node)
            if AccountService.is_opening_balances(node.account, accounts):
                node.kind = "system"
            elif AccountService.is_type_parent(node.account):
                node.kind = "type"

    def finish(node: Node, depth: int, parent_path: str = "") -> None:
        node.depth = depth
        node.postable = node.kind not in ("root", "type") and node.is_leaf
        node.path = f"{parent_path} › {node.account.name}" if parent_path else node.account.name
        node.children.sort(key=lambda n: AccountService.order_key(n.account, order or TYPE_KEYS))
        for child in node.children:
            finish(child, depth + 1, node.path)

    roots.sort(key=lambda n: ROOT_ORDER.index(n.account.name) if n.account.name in ROOT_ORDER else len(ROOT_ORDER))
    for root in roots:
        finish(root, 0)
    return roots


def without_contacts(roots: list[Node]) -> list[Node]:
    """The tree without a person's two accounts and the Contacts parents they sit under: they belong to the People pages,
    not to the Accounts page or the pickers."""
    for node in roots:
        node.children = [
            c for c in node.children if not c.account.contact_account and c.account.system_key not in CONTACT_KEYS
        ]
        without_contacts(node.children)
    return roots


def roots_by_id(accounts: AccountService) -> dict[UUID, str]:
    """Each account's top-level account (Assets, Expenses…), by id."""
    return {n.account.id: r.account.name for r in build_tree(accounts.list()) for n in r.walk()}


def person_labels(accounts: list[AccountRead]) -> tuple[dict[UUID, str], dict[UUID, str]]:
    """For each of a person's accounts that holds entries (`Assets › Contacts › Anu › Inside`): the person it stands for
    (Anu), and what to call the account where one is named (Anu; "Anu (outside the budget)" for an Outside one). Their
    own names (Inside, Outside) say nothing on their own."""
    by_id = {a.id: a for a in accounts}
    people: dict[UUID, str] = {}
    names: dict[UUID, str] = {}
    for a in accounts:
        parent = by_id.get(a.parent_id) if a.parent_id else None
        if not a.contact_account or parent is None or not parent.contact_account:
            continue
        people[a.id] = parent.name
        names[a.id] = f"{parent.name} (outside the budget)" if a.name == OUTSIDE_NAME else parent.name
    return people, names
