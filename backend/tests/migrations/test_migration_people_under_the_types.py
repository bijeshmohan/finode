"""Migration b5d7f9a1c3e6: a person's Inside and Outside accounts become accounts of the four types, under each type's
Contacts, with their ids and entries; `accounts.contact_id` replaces `contact_accounts`. The downgrade puts it back."""

from datetime import UTC, date, datetime
from decimal import Decimal
from uuid import UUID, uuid4

import pytest
import sqlalchemy as sa
from alembic import command
from alembic.config import Config

from finode.config import settings

BEFORE = "a4c6e8f0b2d5"
AFTER = "b5d7f9a1c3e6"
NOW = datetime.now(UTC)
TYPES = {"date": sa.Date(), "amount": sa.Numeric(24, 8), "created": sa.DateTime(), "updated": sa.DateTime()}
ROLES = {
    "receivable": ("Assets", "assets.contacts", "Inside"),
    "receivable_outside": ("Assets", "assets.contacts.outside", "Outside"),
    "payable": ("Liabilities", "liabilities.contacts", "Inside"),
    "payable_outside": ("Liabilities", "liabilities.contacts.outside", "Outside"),
}
NEW_PATHS = {
    "receivable": ("Assets:Cash:Contacts:{}", "assets.cash"),
    "receivable_outside": ("Assets:Reserve:Contacts:{}", "assets.investment"),
    "payable": ("Liabilities:Credit:Contacts:{}", "liabilities.cards"),
    "payable_outside": ("Liabilities:Loan:Contacts:{}", "liabilities.loan"),
}


@pytest.fixture
def alembic(tmp_path, monkeypatch):
    url = f"sqlite:///{tmp_path / 'migrate.db'}"
    monkeypatch.setattr(settings, "database_url", url)
    config = Config("alembic.ini")
    command.upgrade(config, BEFORE)
    engine = sa.create_engine(url)
    yield config, engine
    engine.dispose()


def _insert(c: sa.Connection, table: str, **values) -> UUID:
    values = {"id": uuid4(), "created": NOW, "updated": NOW, **values}
    if table == "contact_accounts":
        del values["updated"]
    columns = (sa.column(k, sa.Uuid() if k == "id" or k.endswith("_id") else TYPES.get(k)) for k in values)
    c.execute(sa.insert(sa.table(table, *columns)).values(**values))
    return values["id"]


def _person(c: sa.Connection, people: tuple[str, ...], types: tuple[str, ...]) -> dict:
    """A book with the given types' parents and people, each on their old accounts."""
    user = uuid4()
    own = {"user_id": user, "book_id": _insert(c, "books", user_id=user, name="My book")}
    ids: dict = {"own": own}
    for root in ("Assets", "Liabilities"):
        ids[root] = _insert(c, "accounts", **own, name=root)
        ids[f"{root}:Contacts"] = _insert(
            c, "accounts", **own, name="Contacts", parent_id=ids[root], system_key=f"{root.lower()}.contacts"
        )
    names = {"assets.cash": "Cash", "liabilities.cards": "Credit", "assets.investment": "Reserve"}
    for key in types:
        root = "Assets" if key.startswith("assets") else "Liabilities"
        ids[key] = _insert(c, "accounts", **own, name=names[key], parent_id=ids[root], system_key=key)
    if "assets.cash" in types:
        ids["bank"] = _insert(c, "accounts", **own, name="HDFC", parent_id=ids["assets.cash"], type="assets.cash")
    for name in people:
        contact = _insert(c, "contacts", user_id=user, name=name)
        for root in ("Assets", "Liabilities"):
            holder = _insert(c, "accounts", **own, name=name, parent_id=ids[f"{root}:Contacts"])
            _insert(c, "contact_accounts", user_id=user, contact_id=contact, account_id=holder, role=root.lower())
            for role, (under, kind, called) in ROLES.items():
                if under == root:
                    ids[name, role] = _insert(c, "accounts", **own, name=called, parent_id=holder, type=kind)
                    _insert(
                        c, "contact_accounts", user_id=user, contact_id=contact, account_id=ids[name, role], role=role
                    )
        ids[name] = contact
    return ids


def _tree(engine: sa.Engine, user: UUID) -> dict[str, tuple[UUID, str | None]]:
    table = sa.table(
        "accounts",
        *(sa.column(k, sa.Uuid()) for k in ("id", "user_id", "parent_id")),
        sa.column("name"),
        sa.column("type"),
    )
    with engine.connect() as c:
        rows = {r.id: r for r in c.execute(sa.select(table).where(table.c.user_id == user))}

    def path(r) -> str:
        return f"{path(rows[r.parent_id])}:{r.name}" if r.parent_id else r.name

    found = {path(r): (r.id, r.type) for r in rows.values()}
    assert len(found) == len(rows), "no two accounts read the same"
    return found


def test_people_move_under_the_types_and_back(alembic):
    config, engine = alembic
    with engine.begin() as c:
        ann = _person(c, ("Ravi", "Uncle"), ("assets.cash", "liabilities.cards", "assets.investment"))
        ben = _person(c, ("Ravi",), ())  # never opened since the types came: their parents are made
        cat = _person(c, (), ("assets.cash",))  # nobody: only the empty Contacts go
        entry = _insert(c, "transactions", **ann["own"], date=date(2026, 1, 5))
        for account, side in ((ann["Ravi", "receivable"], "DEBIT"), (ann["bank"], "CREDIT")):
            _insert(
                c, "postings", **ann["own"], transaction_id=entry, account_id=account, side=side, amount=Decimal("50")
            )
    users = [who["own"]["user_id"] for who in (ann, ben, cat)]
    before = [_tree(engine, user) for user in users]

    command.upgrade(config, AFTER)
    for who, people in ((ann, ("Ravi", "Uncle")), (ben, ("Ravi",))):
        tree = _tree(engine, who["own"]["user_id"])
        for name in people:
            for role, (path, kind) in NEW_PATHS.items():
                assert tree[path.format(name)] == (who[name, role], kind), "the same account, of its type"
        assert not [p for p in tree if p.startswith(("Assets:Contacts", "Liabilities:Contacts"))]
    assert set(_tree(engine, users[2])) == {"Assets", "Assets:Cash", "Assets:Cash:HDFC", "Liabilities"}
    assert "contact_accounts" not in sa.inspect(engine).get_table_names()
    with engine.connect() as c:
        whose = c.execute(
            sa.text("SELECT count(*) FROM accounts a JOIN contacts p ON p.id = a.contact_id AND p.name = a.name")
        ).scalar()
        assert whose == 12, "three people, an account of each type"
        kept = c.execute(sa.text("SELECT count(*) FROM postings p JOIN accounts a ON a.id = p.account_id")).scalar()
        assert kept == 2, "no line lost its account"
    indexes = {i["name"] for i in sa.inspect(engine).get_indexes("accounts")}
    assert {"uq_accounts_contact_type", "uq_accounts_book_system_key", "uq_accounts_book_root_name"} <= indexes

    command.downgrade(config, BEFORE)
    for user, tree in zip(users[:2], before, strict=False):
        after = _tree(engine, user)
        kept_ids = {path: found for path, found in tree.items() if path.endswith(("Inside", "Outside"))}
        assert {path: after[path] for path in kept_ids} == kept_ids, "each account is back where it was"
        assert set(tree) <= set(after)
    with engine.connect() as c:
        assert c.execute(sa.text("SELECT count(*) FROM contact_accounts")).scalar() == 18
