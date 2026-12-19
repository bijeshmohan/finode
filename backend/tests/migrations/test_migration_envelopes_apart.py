"""Migration b9d1f3a5c7e0: envelopes get their own table, apart from categories (2026-12-19). Each spending category
becomes an envelope with its id, and each entry's split is what the envelopes counted from its category lines, so every
envelope holds what it held before. A downgrade gives the categories their envelopes back."""

from datetime import UTC, date, datetime
from decimal import Decimal
from uuid import UUID, uuid4

import pytest
import sqlalchemy as sa
from alembic import command
from alembic.config import Config

from finode.config import settings

BEFORE = "a8c0e2f4b6d9"
AFTER = "b9d1f3a5c7e0"
USER = uuid4()
NOW = datetime.now(UTC)


@pytest.fixture
def alembic(tmp_path, monkeypatch):
    url = f"sqlite:///{tmp_path / 'migrate.db'}"
    monkeypatch.setattr(settings, "database_url", url)
    config = Config("alembic.ini")
    engine = sa.create_engine(url)
    yield config, engine
    engine.dispose()


def _id(name: str, value) -> sa.BindParameter:
    return sa.bindparam(name, value, type_=sa.Uuid())


def _stamp() -> sa.BindParameter:
    return sa.bindparam("t", NOW, type_=sa.DateTime(timezone=True))


def _account(c: sa.Connection, name: str, kind: str | None = None, parent: UUID | None = None) -> UUID:
    account_id = uuid4()
    c.execute(
        sa.text(
            "INSERT INTO accounts (id, user_id, name, parent_id, type, created, updated) "
            "VALUES (:id, :u, :name, :p, :type, :t, :t)"
        ).bindparams(_id("id", account_id), _id("u", USER), _id("p", parent), _stamp(), name=name, type=kind)
    )
    return account_id


def _category(c: sa.Connection, name: str, system_key: str | None = None) -> UUID:
    category_id = uuid4()
    c.execute(
        sa.text(
            "INSERT INTO budget_categories (id, user_id, name, kind, icon, tint, system_key, created, updated) "
            "VALUES (:id, :u, :name, 'spending', 'tag', 'rose', :key, :t, :t)"
        ).bindparams(_id("id", category_id), _id("u", USER), _stamp(), name=name, key=system_key)
    )
    return category_id


def _fill(c: sa.Connection, category_id: UUID, day: date, amount: str) -> None:
    c.execute(
        sa.text(
            "INSERT INTO envelope_moves (id, user_id, date, to_category_id, amount, created, updated) "
            "VALUES (:id, :u, :d, :c, :a, :t, :t)"
        ).bindparams(
            _id("id", uuid4()),
            _id("u", USER),
            _id("c", category_id),
            _stamp(),
            sa.bindparam("d", day, type_=sa.Date()),
            sa.bindparam("a", Decimal(amount), type_=sa.Numeric(24, 8)),
        )
    )


def _entry(c: sa.Connection, day: date, *lines: tuple[UUID, str, str, UUID | None]) -> UUID:
    transaction_id = uuid4()
    c.execute(
        sa.text(
            "INSERT INTO transactions (id, user_id, date, created, updated) VALUES (:id, :u, :d, :t, :t)"
        ).bindparams(_id("id", transaction_id), _id("u", USER), _stamp(), sa.bindparam("d", day, type_=sa.Date()))
    )
    for account_id, side, amount, category_id in lines:
        c.execute(
            sa.text(
                "INSERT INTO postings (id, user_id, transaction_id, account_id, side, amount, category_id, created, "
                "updated) VALUES (:id, :u, :x, :a, :side, :amount, :c, :t, :t)"
            ).bindparams(
                _id("id", uuid4()),
                _id("u", USER),
                _id("x", transaction_id),
                _id("a", account_id),
                _id("c", category_id),
                _stamp(),
                sa.bindparam("amount", Decimal(amount), type_=sa.Numeric(24, 8)),
                side=side,
            )
        )
    return transaction_id


def _spends(c: sa.Connection) -> dict[tuple[str, str], Decimal]:
    rows = c.execute(sa.text("SELECT transaction_id, envelope_id, amount FROM envelope_spends")).all()
    return {(t, e): Decimal(str(a)) for t, e, a in rows}


def test_categories_become_envelopes_and_each_entry_keeps_what_its_envelopes_counted(alembic):
    config, engine = alembic
    command.upgrade(config, BEFORE)
    with engine.begin() as c:
        expenses = _account(c, "Expenses")
        bank = _account(c, "HDFC", "assets.cash")
        fund = _account(c, "Index fund", "assets.investment")
        food, health = _category(c, "Food"), _category(c, "Health")
        uncategorised = _category(c, "Uncategorised", "uncategorised.spending")
        _fill(c, food, date(2026, 10, 1), "100")
        early = _entry(c, date(2026, 9, 15), (expenses, "DEBIT", "30", food), (bank, "CREDIT", "30", None))
        shop = _entry(c, date(2026, 10, 5), (expenses, "DEBIT", "40", food), (bank, "CREDIT", "40", None))
        refund = _entry(c, date(2026, 10, 6), (bank, "DEBIT", "10", None), (expenses, "CREDIT", "10", food))
        doctor = _entry(
            c,
            date(2026, 10, 7),
            (expenses, "DEBIT", "100", health),
            (bank, "CREDIT", "20", None),
            (fund, "CREDIT", "80", None),
        )
        _entry(c, date(2026, 10, 8), (expenses, "DEBIT", "5", uncategorised), (bank, "CREDIT", "5", None))
    command.upgrade(config, AFTER)
    with engine.connect() as c:
        made = c.execute(sa.text("SELECT id, name, icon, tint FROM envelopes ORDER BY name")).all()
        assert [(e[0], e[1], e[2], e[3]) for e in made] == [
            (food.hex, "Food", "tag", "rose"),
            (health.hex, "Health", "tag", "rose"),
        ], "each spending category but the built-in one is an envelope, with its id"
        assert _spends(c) == {
            (shop.hex, food.hex): Decimal(40),
            (refund.hex, food.hex): Decimal(-10),
            (doctor.hex, health.hex): Decimal(20),
        }, "spent from the first fill on; a refund gives back; a bill paid partly outside counts what left the budget"
        assert early.hex not in {t for t, _ in _spends(c)}
        food_held = Decimal(100) - sum(v for (_, e), v in _spends(c).items() if e == food.hex)
        assert food_held == Decimal(70), "Food holds what it held: 100 filled, 40 spent, 10 back"
        columns = {col["name"] for col in sa.inspect(c).get_columns("envelope_moves")}
        assert {"from_envelope_id", "to_envelope_id"} <= columns and "to_category_id" not in columns
        moved = c.execute(sa.text("SELECT to_envelope_id, amount FROM envelope_moves")).all()
        assert [(t, Decimal(str(a))) for t, a in moved] == [(food.hex, Decimal(100))]

    command.downgrade(config, BEFORE)
    with engine.connect() as c:
        tables = set(sa.inspect(c).get_table_names())
        assert "envelopes" not in tables and "envelope_spends" not in tables
        moved = c.execute(sa.text("SELECT to_category_id, amount FROM envelope_moves")).all()
        assert [(t, Decimal(str(a))) for t, a in moved] == [(food.hex, Decimal(100))]
    command.upgrade(config, AFTER)  # and up again
