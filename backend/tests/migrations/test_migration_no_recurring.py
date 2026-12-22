"""Migration a4c6e8f0b2d5: recurring transactions go, and every entry one recorded stays as an ordinary entry."""

from datetime import UTC, date, datetime
from decimal import Decimal
from uuid import uuid4

import pytest
import sqlalchemy as sa
from alembic import command
from alembic.config import Config

from finode.config import settings

BEFORE = "f3b5d7c9e1a4"
AFTER = "a4c6e8f0b2d5"
NOW = datetime.now(UTC)
TYPES = {
    "date": sa.Date(),
    "recurring_date": sa.Date(),
    "start_date": sa.Date(),
    "next_date": sa.Date(),
    "amount": sa.Numeric(24, 8),
    "created": sa.DateTime(),
    "updated": sa.DateTime(),
}
TABLES = {"recurring_transactions", "recurring_postings"}
COLUMNS = {"recurring_id", "recurring_date"}


@pytest.fixture
def alembic(tmp_path, monkeypatch):
    url = f"sqlite:///{tmp_path / 'migrate.db'}"
    monkeypatch.setattr(settings, "database_url", url)
    config = Config("alembic.ini")
    engine = sa.create_engine(url)
    yield config, engine
    engine.dispose()


def _insert(c: sa.Connection, table: str, **values):
    values = {"id": uuid4(), "created": NOW, "updated": NOW, **values}
    columns = (sa.column(k, sa.Uuid() if k == "id" or k.endswith("_id") else TYPES.get(k)) for k in values)
    c.execute(sa.insert(sa.table(table, *columns)).values(**values))
    return values["id"]


def _entries(c: sa.Connection) -> list:
    return list(
        c.execute(
            sa.text(
                "SELECT t.id, t.date, t.payee, t.created_via, p.account_id, p.side, p.amount "
                "FROM transactions t JOIN postings p ON p.transaction_id = t.id ORDER BY t.date, p.side"
            )
        ).all()
    )


def _shape(engine: sa.Engine) -> tuple[set[str], set[str]]:
    seen = sa.inspect(engine)
    return TABLES & set(seen.get_table_names()), COLUMNS & {c["name"] for c in seen.get_columns("transactions")}


def test_the_rules_go_and_the_entries_they_recorded_stay(alembic):
    config, engine = alembic
    command.upgrade(config, BEFORE)
    user = uuid4()
    with engine.begin() as c:
        own = {"user_id": user, "book_id": _insert(c, "books", user_id=user, name="My book")}
        bank = _insert(c, "accounts", **own, name="Bank", type="assets.cash")
        rent = _insert(c, "accounts", **own, name="Expenses")
        rule = _insert(
            c,
            "recurring_transactions",
            user_id=user,
            frequency="monthly",
            every=1,
            start_date=date(2026, 11, 1),
            next_date=date(2027, 1, 1),
            active=True,
        )
        for account, side in ((rent, "debit"), (bank, "credit")):
            _insert(
                c,
                "recurring_postings",
                user_id=user,
                recurring_id=rule,
                account_id=account,
                side=side,
                amount=Decimal(900),
                position=0,
            )
        recorded = {"recurring_id": rule, "recurring_date": date(2026, 12, 1), "created_via": "recurring"}
        for day, extra in ((date(2026, 12, 1), recorded), (date(2026, 12, 2), {})):
            entry = _insert(c, "transactions", **own, date=day, payee="Landlord", **extra)
            for account, side in ((rent, "DEBIT"), (bank, "CREDIT")):
                _insert(c, "postings", **own, transaction_id=entry, account_id=account, side=side, amount=Decimal(900))
        before = _entries(c)
    assert len(before) == 4 and _shape(engine) == (TABLES, COLUMNS)

    command.upgrade(config, AFTER)
    assert _shape(engine) == (set(), set())
    with engine.connect() as c:
        assert _entries(c) == before

    command.downgrade(config, BEFORE)
    assert _shape(engine) == (TABLES, COLUMNS), "the tables come back, empty"
    with engine.connect() as c:
        assert _entries(c) == before
        assert c.execute(sa.text("SELECT count(*) FROM recurring_transactions")).scalar_one() == 0
