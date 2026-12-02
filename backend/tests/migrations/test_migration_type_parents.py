"""The type-parents migration: Bank Account, Cash and Prepaid Wallet fold into Cash, Credit Card is Credit, each type
gets its own parent account under its root and every account of the type moves under it; a saved order of the types
becomes the two. The downgrade moves the accounts back under their roots and drops the parents."""

import pytest
import sqlalchemy as sa
from alembic import command
from alembic.config import Config

from finode.config import settings

USER = "00000000-0000-4000-8000-0000000000aa"
BEFORE = "b2d4f6a8c0e1"
AFTER = "c3e5a7b9d1f2"
NOW = "2026-01-01 00:00:00"


@pytest.fixture
def alembic(tmp_path, monkeypatch):
    url = f"sqlite:///{tmp_path / 'migrate.db'}"
    monkeypatch.setattr(settings, "database_url", url)
    engine = sa.create_engine(url)
    command.upgrade(Config("alembic.ini"), BEFORE)
    yield Config("alembic.ini"), engine
    engine.dispose()


def _id(n: int) -> str:
    return f"00000000-0000-4000-8000-{n:012x}"


IDS = {
    name: _id(n)
    for n, name in enumerate(
        ["Assets", "Liabilities", "Equity", "HDFC", "Cash", "Paytm", "Amex", "Asha", "Opening"], start=1
    )
}


def _account(connection, name, parent=None, type_=None, key=None):
    connection.execute(
        sa.text(
            "INSERT INTO accounts (id, user_id, name, parent_id, type, bill_rounding, pinned, created, updated) "
            "VALUES (:id, :u, :n, :p, :k, 'none', 0, :t, :t)"
        ),
        {"id": IDS[key or name], "u": USER, "n": name, "p": parent and IDS[parent], "k": type_, "t": NOW},
    )


def _books(engine):
    """Roots, one account of each old type, a person's account, Opening Balances and an entry between HDFC and Amex."""
    with engine.begin() as c:
        c.exec_driver_sql("PRAGMA foreign_keys=OFF")
        for root in ("Assets", "Liabilities", "Equity"):
            _account(c, root)
        _account(c, "Opening Balances", "Equity", key="Opening")
        _account(c, "HDFC", "Assets", "assets.bank")
        _account(c, "Cash", "Assets", "assets.cash")
        _account(c, "Paytm", "Assets", "assets.wallet")
        _account(c, "Amex", "Liabilities", "liabilities.cards")
        _account(c, "Due from Asha", "Assets", key="Asha")
        c.execute(
            sa.text(
                "INSERT INTO profiles (user_id, currency, account_type_order, created, updated) VALUES (:u, 'INR', "
                "'liabilities.cards,assets.wallet,assets.bank,assets.cash', :t, :t)"
            ),
            {"u": USER, "t": NOW},
        )
        c.execute(
            sa.text(
                "INSERT INTO transactions (id, user_id, date, created, updated) VALUES (:id, :u, '2026-02-01', :t, :t)"
            ),
            {"id": _id(0xD1), "u": USER, "t": NOW},
        )
        for n, (account, side) in enumerate((("HDFC", "DEBIT"), ("Amex", "CREDIT")), start=1):
            c.execute(
                sa.text(
                    "INSERT INTO postings (id, user_id, transaction_id, account_id, side, amount, created, updated) "
                    "VALUES (:id, :u, :tx, :a, :s, 100, :t, :t)"
                ),
                {"id": _id(0xE0 + n), "u": USER, "tx": _id(0xD1), "a": IDS[account], "s": side, "t": NOW},
            )


def _rows(engine, columns="id, name, parent_id, type, system_key"):
    """Every account by id."""
    with engine.connect() as c:
        return {str(r.id): r for r in c.execute(sa.text(f"SELECT {columns} FROM accounts")).all()}


def test_every_account_moves_under_its_types_parent(alembic):
    config, engine = alembic
    _books(engine)
    command.upgrade(config, AFTER)
    rows = _rows(engine)
    cash = next(r for r in rows.values() if r.system_key == "assets.cash")
    credit = next(r for r in rows.values() if r.system_key == "liabilities.cards")
    assert (cash.name, str(cash.parent_id)) == ("Cash", IDS["Assets"]) and cash.type is None
    assert (credit.name, str(credit.parent_id)) == ("Credit", IDS["Liabilities"]) and credit.type is None
    # The account called Cash sits under the Cash parent too: Assets › Cash › Cash.
    for name in ("HDFC", "Cash", "Paytm"):
        assert (rows[IDS[name]].type, rows[IDS[name]].parent_id) == ("assets.cash", cash.id)
    assert (rows[IDS["Amex"]].type, rows[IDS["Amex"]].parent_id) == ("liabilities.cards", credit.id)
    # A person's account and Opening Balances stay where they were.
    assert str(rows[IDS["Asha"]].parent_id) == IDS["Assets"] and rows[IDS["Asha"]].type is None
    assert str(rows[IDS["Opening"]].parent_id) == IDS["Equity"]
    with engine.connect() as c:
        assert c.execute(sa.text("SELECT count(*) FROM postings")).scalar() == 2
        order = c.execute(sa.text("SELECT account_type_order FROM profiles")).scalar()
    assert order == "liabilities.cards,assets.cash"


def test_one_parent_of_a_type_per_person(alembic):
    config, engine = alembic
    _books(engine)
    command.upgrade(config, AFTER)
    with engine.begin() as c, pytest.raises(sa.exc.IntegrityError):
        c.execute(
            sa.text(
                "INSERT INTO accounts (id, user_id, name, parent_id, system_key, bill_rounding, pinned, created, "
                "updated) VALUES (:id, :u, 'Cash again', :p, 'assets.cash', 'none', 0, :t, :t)"
            ),
            {"id": _id(0xF1), "u": USER, "p": IDS["Assets"], "t": NOW},
        )


def test_the_old_types_are_refused_after(alembic):
    config, engine = alembic
    _books(engine)
    command.upgrade(config, AFTER)
    with engine.begin() as c, pytest.raises(sa.exc.IntegrityError):
        c.execute(sa.text("UPDATE accounts SET type = 'assets.bank' WHERE id = :id"), {"id": IDS["HDFC"]})


def test_downgrade_moves_accounts_back_under_their_roots(alembic):
    config, engine = alembic
    _books(engine)
    command.upgrade(config, AFTER)
    command.downgrade(config, BEFORE)
    rows = _rows(engine, "id, name, parent_id, type")
    for name in ("HDFC", "Cash", "Paytm"):
        assert (str(rows[IDS[name]].parent_id), rows[IDS[name]].type) == (IDS["Assets"], "assets.cash")
    assert (str(rows[IDS["Amex"]].parent_id), rows[IDS["Amex"]].type) == (IDS["Liabilities"], "liabilities.cards")
    assert sorted(rows) == sorted(IDS.values())
