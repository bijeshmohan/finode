"""People inside and outside the budget: a person's account under Contacts becomes `Inside` under an account named after
them, which also holds a new `Outside`. Ids, entries and balances stay; the downgrade puts it back while nothing was
recorded outside the budget."""

from uuid import UUID

import pytest
import sqlalchemy as sa
from alembic import command
from alembic.config import Config

from finode.config import settings

BEFORE = "b8d0f2a4c6e7"
AFTER = "c0e2a4b6d8f1"
NOW = "2026-01-01 00:00:00"
ANN = "00000000-0000-4000-8000-0000000000aa"
ASSETS, LIABILITIES = "00000000-0000-4000-8000-000000000001", "00000000-0000-4000-8000-000000000002"
OWED, OWE = "00000000-0000-4000-8000-000000000003", "00000000-0000-4000-8000-000000000004"
DUE_FROM, DUE_TO = "00000000-0000-4000-8000-000000000005", "00000000-0000-4000-8000-000000000006"
RAVI = "00000000-0000-4000-8000-000000000007"


@pytest.fixture
def alembic(tmp_path, monkeypatch):
    url = f"sqlite:///{tmp_path / 'migrate.db'}"
    monkeypatch.setattr(settings, "database_url", url)
    engine = sa.create_engine(url)
    command.upgrade(Config("alembic.ini"), BEFORE)
    account = sa.text(
        "INSERT INTO accounts (id, user_id, name, parent_id, type, system_key, bill_rounding, pinned, created, updated) "
        "VALUES (:id, :u, :n, :p, :k, :s, 'none', 0, :t, :t)"
    )
    with engine.begin() as c:
        c.exec_driver_sql("PRAGMA foreign_keys=OFF")
        for row in (
            (ASSETS, "Assets", None, None, None),
            (LIABILITIES, "Liabilities", None, None, None),
            (OWED, "Contacts", ASSETS, None, "assets.contacts"),
            (OWE, "Contacts", LIABILITIES, None, "liabilities.contacts"),
            (DUE_FROM, "Ravi", OWED, "assets.contacts", None),
            (DUE_TO, "Ravi", OWE, "liabilities.contacts", None),
        ):
            ident, name, parent, key, system = row
            c.execute(account, {"id": ident, "u": ANN, "n": name, "p": parent, "k": key, "s": system, "t": NOW})
        c.execute(
            sa.text("INSERT INTO contacts (id, user_id, name, created, updated) VALUES (:id, :u, 'Ravi', :t, :t)"),
            {"id": RAVI, "u": ANN, "t": NOW},
        )
        for n, (account_id, role) in enumerate(((DUE_FROM, "receivable"), (DUE_TO, "payable")), start=10):
            c.execute(
                sa.text(
                    "INSERT INTO contact_accounts (id, user_id, contact_id, account_id, role, created) "
                    "VALUES (:id, :u, :c, :a, :r, :t)"
                ),
                {
                    "id": f"00000000-0000-4000-8000-0000000000{n}",
                    "u": ANN,
                    "c": RAVI,
                    "a": account_id,
                    "r": role,
                    "t": NOW,
                },
            )
    yield Config("alembic.ini"), engine
    engine.dispose()


def _tree(engine):
    with engine.connect() as c:
        rows = c.execute(sa.text("SELECT id, name, parent_id, type FROM accounts")).all()
        roles = {key(a): role for a, role in c.execute(sa.text("SELECT account_id, role FROM contact_accounts")).all()}
    by_id = {key(r.id): r for r in rows}

    def path(r):
        names = [r.name]
        while r.parent_id is not None:
            r = by_id[key(r.parent_id)]
            names.append(r.name)
        return ":".join(reversed(names))

    return {path(r): (key(r.id), r.type, roles.get(key(r.id))) for r in rows}


def key(value) -> str:
    """An id however SQLite holds it (with or without its dashes)."""
    return str(UUID(str(value)))


def test_a_person_gets_inside_and_outside_and_back(alembic):
    config, engine = alembic
    command.upgrade(config, AFTER)
    tree = _tree(engine)
    assert tree["Assets:Contacts:Ravi:Inside"] == (DUE_FROM, "assets.contacts", "receivable"), "the same account"
    assert tree["Liabilities:Contacts:Ravi:Inside"] == (DUE_TO, "liabilities.contacts", "payable")
    assert tree["Assets:Contacts:Ravi:Outside"][1:] == ("assets.contacts.outside", "receivable_outside")
    assert tree["Liabilities:Contacts:Ravi:Outside"][1:] == ("liabilities.contacts.outside", "payable_outside")
    assert tree["Assets:Contacts:Ravi"][1:] == (None, "assets")
    assert tree["Liabilities:Contacts:Ravi"][1:] == (None, "liabilities")
    with engine.connect() as c:
        assert c.execute(sa.text("SELECT count(*) FROM party_obligations WHERE outside")).scalar() == 0
    command.downgrade(config, BEFORE)
    tree = _tree(engine)
    assert tree["Assets:Contacts:Ravi"] == (DUE_FROM, "assets.contacts", "receivable")
    assert tree["Liabilities:Contacts:Ravi"] == (DUE_TO, "liabilities.contacts", "payable")
    assert len(tree) == 6


def test_the_downgrade_waits_while_something_is_owed_outside(alembic):
    config, engine = alembic
    command.upgrade(config, AFTER)
    with engine.begin() as c:
        outside = c.execute(
            sa.text("SELECT account_id FROM contact_accounts WHERE role = 'receivable_outside'")
        ).scalar()
        c.exec_driver_sql("PRAGMA foreign_keys=OFF")
        c.execute(
            sa.text(
                "INSERT INTO postings (id, user_id, transaction_id, account_id, side, amount, created, updated) "
                "VALUES ('00000000-0000-4000-8000-000000000099', :u, '00000000-0000-4000-8000-000000000098', :a, "
                "'DEBIT', 100, :t, :t)"
            ),
            {"u": ANN, "a": outside, "t": NOW},
        )
    with pytest.raises(RuntimeError, match="outside the budget"):
        command.downgrade(config, BEFORE)
