"""Migration e2a4c6b8d0f3: everyone who has recorded anything gets one book, and their accounts, entries and lines go in
it; roots and types' parents are unique per book. Nothing else changes, and the downgrade takes the books away."""

from datetime import UTC, date, datetime
from decimal import Decimal
from uuid import uuid4

import pytest
import sqlalchemy as sa
from alembic import command
from alembic.config import Config

from finode.config import settings

BEFORE = "d1f3b5a7c9e2"
AFTER = "e2a4c6b8d0f3"
NOW = datetime.now(UTC)
UUID_COLUMNS = {"id", "user_id", "parent_id", "transaction_id", "account_id"}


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
    types = {
        **dict.fromkeys(UUID_COLUMNS, sa.Uuid()),
        **dict.fromkeys(("created", "updated"), sa.DateTime(timezone=True)),
        "date": sa.Date(),
        "amount": sa.Numeric(24, 8),
    }
    c.execute(sa.insert(sa.table(table, *(sa.column(k, types.get(k)) for k in values))).values(**values))
    return values["id"]


def _ledger(c: sa.Connection, user) -> None:
    """A bank account and one expense."""
    roots = {n: _insert(c, "accounts", user_id=user, name=n) for n in ("Assets", "Expenses")}
    cash = _insert(c, "accounts", user_id=user, name="Cash", parent_id=roots["Assets"], system_key="assets.cash")
    bank = _insert(c, "accounts", user_id=user, name="HDFC", parent_id=cash, type="assets.cash")
    entry = _insert(c, "transactions", user_id=user, date=date(2026, 12, 1))
    for account, side in ((roots["Expenses"], "DEBIT"), (bank, "CREDIT")):
        _insert(
            c, "postings", user_id=user, transaction_id=entry, account_id=account, side=side, amount=Decimal("40.5")
        )


def _rows(c: sa.Connection, table: str) -> list:
    columns = [k["name"] for k in sa.inspect(c).get_columns(table) if k["name"] != "book_id"]
    return sorted(map(tuple, c.execute(sa.text(f"SELECT {', '.join(columns)} FROM {table}")).all()), key=str)


def _snapshot(c: sa.Connection) -> dict[str, list]:
    return {t: _rows(c, t) for t in ("accounts", "transactions", "postings")}


def test_each_person_gets_one_book_with_everything_in_it(alembic):
    config, engine = alembic
    command.upgrade(config, BEFORE)
    ana, ben = uuid4(), uuid4()
    with engine.begin() as c:
        _ledger(c, ana)
        _ledger(c, ben)
        before = _snapshot(c)
    command.upgrade(config, AFTER)
    with engine.connect() as c:
        books = dict(c.execute(sa.text("SELECT user_id, id FROM books")).all())
        assert set(books) == {ana.hex, ben.hex}
        for table, count in (("accounts", 8), ("transactions", 2), ("postings", 4)):
            rows = c.execute(sa.text(f"SELECT user_id, book_id FROM {table}")).all()
            assert len(rows) == count and all(books[u] == b for u, b in rows), table
        assert _snapshot(c) == before, "nothing else changed"
        named = {i["name"] for i in sa.inspect(c).get_indexes("accounts")}
        assert {"uq_accounts_book_root_name", "uq_accounts_book_system_key"} <= named
        assert not {"uq_accounts_user_root_name", "uq_accounts_user_system_key"} & named
    with engine.begin() as c, pytest.raises(sa.exc.IntegrityError):
        c.execute(
            sa.text(
                "INSERT INTO books (id, user_id, name, created, updated) SELECT 'x', user_id, 'B', created, updated FROM books"
            )
        )

    command.downgrade(config, BEFORE)
    with engine.connect() as c:
        assert _snapshot(c) == before
        assert "books" not in sa.inspect(c).get_table_names()
        assert "book_id" not in {k["name"] for k in sa.inspect(c).get_columns("postings")}
    command.upgrade(config, AFTER)  # and up again


def test_a_line_on_someone_elses_account_stops_it(alembic):
    config, engine = alembic
    command.upgrade(config, BEFORE)
    ana, ben = uuid4(), uuid4()
    with engine.begin() as c:
        theirs = _insert(c, "accounts", user_id=ben, name="Assets")
        entry = _insert(c, "transactions", user_id=ana, date=date(2026, 12, 1))
        _insert(c, "postings", user_id=ana, transaction_id=entry, account_id=theirs, side="DEBIT", amount=Decimal(1))
    with pytest.raises(RuntimeError, match="another person's accounts"):
        command.upgrade(config, AFTER)
    with engine.connect() as c:
        assert "books" not in sa.inspect(c).get_table_names()
