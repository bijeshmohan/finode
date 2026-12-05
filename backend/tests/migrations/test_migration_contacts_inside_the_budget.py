"""The Contacts migration: a person's two accounts move from straight under Assets and Liabilities to under a Contacts
parent of their own, take the person's name and the Contacts key as their type, and a settlement's category on them is
taken off. The downgrade puts them back with their old names and refuses while a forgiven debt is recorded."""

import pytest
import sqlalchemy as sa
from alembic import command
from alembic.config import Config

from finode.config import settings

USER = "000000000000400080000000000000aa"
OTHER = "000000000000400080000000000000bb"
BEFORE = "d4f6b8c0e2a3"
AFTER = "e5a7c9d1f3b4"
NOW = "2026-01-01 00:00:00"


def _id(n: int) -> str:
    return f"{n:032x}"


ASSETS, LIABILITIES, EXPENSES, BANK, FROM, TO = (_id(i) for i in range(1, 7))
OTHER_ASSETS = _id(20)
CONTACT, DINING, ENTRY, SETTLE = _id(30), _id(31), _id(32), _id(33)


@pytest.fixture
def alembic(tmp_path, monkeypatch):
    url = f"sqlite:///{tmp_path / 'migrate.db'}"
    monkeypatch.setattr(settings, "database_url", url)
    engine = sa.create_engine(url)
    command.upgrade(Config("alembic.ini"), BEFORE)
    with engine.begin() as c:
        c.exec_driver_sql("PRAGMA foreign_keys=OFF")
        account = sa.text(
            "INSERT INTO accounts (id, user_id, name, parent_id, type, bill_rounding, pinned, created, updated) "
            "VALUES (:id, :u, :n, :p, :k, 'none', :pin, :t, :t)"
        )
        for id_, user, name, parent, key, pin in (
            (ASSETS, USER, "Assets", None, None, 0),
            (LIABILITIES, USER, "Liabilities", None, None, 0),
            (EXPENSES, USER, "Expenses", None, None, 0),
            (BANK, USER, "HDFC", ASSETS, "assets.cash", 0),
            (FROM, USER, "Due from Asha", ASSETS, None, 1),
            (TO, USER, "Due to Asha", LIABILITIES, None, 0),
            (OTHER_ASSETS, OTHER, "Assets", None, None, 0),
        ):
            c.execute(account, {"id": id_, "u": user, "n": name, "p": parent, "k": key, "pin": pin, "t": NOW})
        c.execute(
            sa.text("INSERT INTO contacts (id, user_id, name, created, updated) VALUES (:id, :u, 'Asha', :t, :t)"),
            {"id": CONTACT, "u": USER, "t": NOW},
        )
        for n, (account_id, role) in enumerate(((FROM, "receivable"), (TO, "payable")), start=40):
            c.execute(
                sa.text(
                    "INSERT INTO contact_accounts (id, user_id, contact_id, account_id, role, created) "
                    "VALUES (:id, :u, :c, :a, :r, :t)"
                ),
                {"id": _id(n), "u": USER, "c": CONTACT, "a": account_id, "r": role, "t": NOW},
            )
        c.execute(
            sa.text(
                "INSERT INTO budget_categories (id, user_id, name, kind, icon, created, updated) "
                "VALUES (:id, :u, 'Dining', 'spending', 'utensils', :t, :t)"
            ),
            {"id": DINING, "u": USER, "t": NOW},
        )
        # Paying Asha back for a dinner she paid: the line to "Due to Asha" carried the dinner's category.
        c.execute(
            sa.text("INSERT INTO transactions (id, user_id, date, created, updated) VALUES (:id, :u, :d, :t, :t)"),
            {"id": ENTRY, "u": USER, "d": "2026-01-02", "t": NOW},
        )
        posting = sa.text(
            "INSERT INTO postings (id, user_id, transaction_id, account_id, side, amount, category_id, created, "
            "updated) VALUES (:id, :u, :e, :a, :s, 300, :cat, :t, :t)"
        )
        c.execute(posting, {"id": _id(50), "u": USER, "e": ENTRY, "a": TO, "s": "DEBIT", "cat": DINING, "t": NOW})
        c.execute(posting, {"id": _id(51), "u": USER, "e": ENTRY, "a": BANK, "s": "CREDIT", "cat": None, "t": NOW})
    yield Config("alembic.ini"), engine
    engine.dispose()


def _accounts(engine):
    with engine.connect() as c:
        rows = c.execute(sa.text("SELECT id, user_id, name, parent_id, type, system_key, pinned FROM accounts")).all()
    return {r.id: r for r in rows}


def test_a_persons_accounts_move_under_contacts(alembic):
    config, engine = alembic
    command.upgrade(config, AFTER)
    accounts = _accounts(engine)
    parents = {r.system_key: r for r in accounts.values() if r.system_key}
    assert set(parents) == {"assets.contacts", "liabilities.contacts"}, "only for the person who has contacts"
    assert {(p.name, p.parent_id, p.user_id) for p in parents.values()} == {
        ("Contacts", ASSETS, USER),
        ("Contacts", LIABILITIES, USER),
    }
    owed, owing = accounts[FROM], accounts[TO]
    assert (owed.name, owed.type, owed.pinned) == ("Asha", "assets.contacts", 0)
    assert (owing.name, owing.type) == ("Asha", "liabilities.contacts")
    assert str(owed.parent_id).replace("-", "") == str(parents["assets.contacts"].id).replace("-", "")
    assert str(owing.parent_id).replace("-", "") == str(parents["liabilities.contacts"].id).replace("-", "")
    with engine.connect() as c:
        cats = dict(c.execute(sa.text("SELECT account_id, category_id FROM postings")).all())
        assert cats == {TO: None, BANK: None}, "the settlement's category is taken off; the bill counts on its day"
        assert c.execute(sa.text("SELECT count(*) FROM transactions")).scalar() == 1


def test_the_downgrade_puts_them_back(alembic):
    config, engine = alembic
    command.upgrade(config, AFTER)
    command.downgrade(config, BEFORE)
    accounts = _accounts(engine)
    assert not any(r.system_key for r in accounts.values())
    assert (accounts[FROM].name, accounts[FROM].parent_id, accounts[FROM].type) == ("Due from Asha", ASSETS, None)
    assert (accounts[TO].name, accounts[TO].parent_id, accounts[TO].type) == ("Due to Asha", LIABILITIES, None)


def test_the_downgrade_refuses_while_a_debt_is_forgiven(alembic):
    config, engine = alembic
    command.upgrade(config, AFTER)
    with engine.begin() as c:
        c.exec_driver_sql("PRAGMA foreign_keys=OFF")
        c.execute(
            sa.text(
                "INSERT INTO party_transactions (id, user_id, contact_id, transaction_id, purpose, direction, created) "
                "VALUES (:id, :u, :c, :e, 'forgiven', 'sent', :t)"
            ),
            {"id": _id(60), "u": USER, "c": CONTACT, "e": ENTRY, "t": NOW},
        )
    with pytest.raises(RuntimeError, match="forgiven"):
        command.downgrade(config, BEFORE)
